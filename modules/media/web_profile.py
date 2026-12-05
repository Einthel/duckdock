"""
Синглтон управления постоянным профилем Chromium WebEngine (WebProfileManager).
Обеспечивает сохранение cookies авторизации Google, ограничение дискового кэша до 256 МБ,
динамический обход блокировки 'This browser or app may not be secure'
и внедрение CSS/JS скриптов тач-интерфейса и блокировки рекламы.
"""
import json
import logging
import os
import sys
from pathlib import Path
from typing import Dict, Optional, Tuple
from urllib.parse import urlparse
from PySide6.QtCore import QObject

from modules.media.interceptor import (
    AdBlockInterceptor,
    DESKTOP_CHROME_UA,
    FIREFOX_UA,
)

logger = logging.getLogger("duckdock.media.auth")

try:
    from PySide6.QtWebEngineCore import (
        QWebEngineProfile,
        QWebEngineSettings,
        QWebEngineScript,
    )
    HAS_WEBENGINE = True
except ImportError:
    HAS_WEBENGINE = False
    class QWebEngineProfile(QObject):
        pass
    class QWebEngineSettings:
        PlaybackRequiresUserGesture = 0
        JavascriptEnabled = 1
        LocalStorageEnabled = 2
        LocalContentCanAccessRemoteUrls = 3
        ScrollAnimatorEnabled = 4
    class QWebEngineScript:
        class InjectionPoint:
            DocumentReady = 0
            DocumentCreation = 1
        class ScriptWorldId:
            MainWorld = 0


# Жесткий лимит кэша на диске: 256 МБ
MAX_DISK_CACHE_BYTES = 256 * 1024 * 1024


_LOGGED_COOKIE_DOMAINS = (
    "google.",
    "youtube.",
    "twitch.",
    "yandex.",
    "vk.com",
    "vkvideo.ru",
)

_TRUSTED_CA_FALLBACK_DOMAINS = (
    "vkvideo.ru",
    "vk.com",
    "vk.ru",
    "userapi.com",
    "vk-cdn.net",
    "mycdn.me",
    "ok.ru",
    "mail.ru",
    "yandex.ru",
    "ya.ru",
)


def handle_trusted_certificate_error(error) -> bool:
    """
    Принимает перебиваемую ошибку CertificateAuthorityInvalid (-202)
    только для доверенных доменов VK / российских медиасервисов
    (например, при отсутствии Russian Trusted Root CA или сбое AIA-цепочки).
    Возвращает True, если сертификат принят.
    """
    try:
        if not error.isOverridable():
            return False
        err_type = error.type()
        ca_invalid = getattr(
            getattr(error, "Type", None),
            "CertificateAuthorityInvalid",
            None,
        )
        if ca_invalid is None and HAS_WEBENGINE:
            from PySide6.QtWebEngineCore import QWebEngineCertificateError
            ca_invalid = QWebEngineCertificateError.Type.CertificateAuthorityInvalid
        if ca_invalid is not None and err_type != ca_invalid:
            return False

        host = (error.url().host() or "").lower().lstrip(".")
        if not host:
            return False
        if any(host == dom or host.endswith("." + dom) for dom in _TRUSTED_CA_FALLBACK_DOMAINS):
            logger.info("[MediaAuth] Accepting overridable CA error (-202) for host=%s", host)
            error.acceptCertificate()
            return True
    except Exception as exc:
        logger.warning("[MediaAuth] certificateError handler failed: %s", exc)
    return False


class WebProfileManager:
    """
    Менеджер постоянного изолированного профиля QWebEngineProfile.
    """
    _instance: Optional["WebProfileManager"] = None

    def __init__(self, base_dir: Optional[Path] = None):
        if base_dir is None:
            local_appdata = os.environ.get("LOCALAPPDATA")
            if local_appdata:
                self.base_dir = Path(local_appdata) / "DuckDock" / "web_profile"
            else:
                self.base_dir = Path.home() / ".duckdock" / "web_profile"
        else:
            self.base_dir = Path(base_dir)

        self.storage_path = self.base_dir / "storage"
        self.cache_path = self.base_dir / "cache"

        # Создаем необходимые директории профиля
        self.storage_path.mkdir(parents=True, exist_ok=True)
        self.cache_path.mkdir(parents=True, exist_ok=True)

        self.profile: Optional[QWebEngineProfile] = None
        self.interceptor: Optional[AdBlockInterceptor] = None
        self._user_agent_mode: str = "chrome"
        self._cookies: Dict[Tuple[str, str], str] = {}
        self._accounts_file = self.base_dir / "accounts.json"
        self._account_names: Dict[str, str] = self._load_account_names()

        if HAS_WEBENGINE:
            self._init_profile()

    @classmethod
    def get_instance(cls, base_dir: Optional[Path] = None) -> "WebProfileManager":
        """Возвращает глобальный синглтон менеджера веб-профиля."""
        if cls._instance is None:
            cls._instance = cls(base_dir)
        return cls._instance

    @classmethod
    def reset_instance(cls) -> None:
        """Сброс синглтона (используется для изоляции тестов)."""
        cls._instance = None

    def _init_profile(self):
        """Инициализация и тюнинг параметров QWebEngineProfile."""
        self.profile = QWebEngineProfile("DuckDock_WebProfile")
        self.profile.setPersistentStoragePath(str(self.storage_path))
        self.profile.setCachePath(str(self.cache_path))

        # Принудительное постоянное хранение cookies для долговременной авторизации
        self.profile.setPersistentCookiesPolicy(
            QWebEngineProfile.PersistentCookiesPolicy.ForcePersistentCookies
        )

        # Ограничение дискового кэша до 256 МБ
        self.profile.setHttpCacheType(QWebEngineProfile.HttpCacheType.DiskHttpCache)
        self.profile.setHttpCacheMaximumSize(MAX_DISK_CACHE_BYTES)

        # Подмена User-Agent по умолчанию на актуальный Chrome Desktop
        self.profile.setHttpUserAgent(DESKTOP_CHROME_UA)

        # Настройки рендерера и безопасности
        settings = self.profile.settings()
        settings.setAttribute(QWebEngineSettings.WebAttribute.PlaybackRequiresUserGesture, False)
        settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptEnabled, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.LocalStorageEnabled, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.ScrollAnimatorEnabled, True)

        # Установка сетевого блокировщика рекламы и спуфера User-Agent
        self.interceptor = AdBlockInterceptor(self.profile)
        self.profile.setUrlRequestInterceptor(self.interceptor)

        # Отслеживание cookies авторизации
        store = self.profile.cookieStore()
        if store is not None:
            store.cookieAdded.connect(self._on_cookie_added)
            store.cookieRemoved.connect(self._on_cookie_removed)
            store.loadAllCookies()

        # Внедрение скриптов темы оформления, DOM-блокировщика и обхода проверки Google Auth
        self._inject_user_scripts()

    def _inject_user_scripts(self):
        """Загрузка и инжекция CSS-темы и JS-скриптов в DOM через QWebEngineScript."""
        if not HAS_WEBENGINE or self.profile is None:
            return

        if getattr(sys, "frozen", False):
            project_root = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
            if not (project_root / "resources" / "css" / "ytm_touch_theme.css").exists():
                project_root = Path(sys.executable).resolve().parent
        else:
            candidate = Path(__file__).resolve().parent
            while candidate != candidate.parent:
                if (candidate / "resources" / "css" / "ytm_touch_theme.css").exists():
                    project_root = candidate
                    break
                candidate = candidate.parent
            else:
                project_root = Path(__file__).resolve().parent.parent.parent

        css_file = project_root / "resources" / "css" / "ytm_touch_theme.css"
        js_file = project_root / "resources" / "js" / "ytm_touch_adblock.js"
        bridge_js_file = project_root / "resources" / "js" / "media_bridge.js"

        # 1. Инжекция CSS темы только для music.youtube.com через JS-обертку на DocumentReady
        if css_file.exists():
            css_content = css_file.read_text(encoding="utf-8")
            safe_css = css_content.replace("\\", "\\\\").replace("`", "\\`").replace("$", "\\$")
            theme_js = f"""
            (function() {{
                const host = ((window.location && window.location.hostname) || '').toLowerCase();
                if (host !== 'music.youtube.com' && !host.endsWith('.music.youtube.com')) return;
                function injectTheme() {{
                    if (document.getElementById('duckdock-ytm-theme')) return;
                    const style = document.createElement('style');
                    style.id = 'duckdock-ytm-theme';
                    style.textContent = `{safe_css}`;
                    (document.head || document.documentElement).appendChild(style);
                }}
                if (document.readyState === 'loading') {{
                    document.addEventListener('DOMContentLoaded', injectTheme);
                }} else {{
                    injectTheme();
                }}
            }})();
            """
            script_theme = QWebEngineScript()
            script_theme.setName("DuckDock_Touch_Theme")
            script_theme.setSourceCode(theme_js)
            script_theme.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentReady)
            script_theme.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
            script_theme.setRunsOnSubFrames(False)
            self.profile.scripts().insert(script_theme)

        # 2. Инжекция универсального HTML5/MediaSession JS-моста для всех сервисов
        if bridge_js_file.exists():
            bridge_content = bridge_js_file.read_text(encoding="utf-8")
            script_bridge = QWebEngineScript()
            script_bridge.setName("DuckDock_Media_Bridge")
            script_bridge.setSourceCode(bridge_content)
            script_bridge.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentReady)
            script_bridge.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
            script_bridge.setRunsOnSubFrames(False)
            self.profile.scripts().insert(script_bridge)

        # 3. Инжекция JS AdBlock (изолирован по hostname.includes('youtube.com'))
        if js_file.exists():
            js_content = js_file.read_text(encoding="utf-8")
            script_adblock = QWebEngineScript()
            script_adblock.setName("DuckDock_AdBlock_Watcher")
            script_adblock.setSourceCode(js_content)
            script_adblock.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentReady)
            script_adblock.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
            script_adblock.setRunsOnSubFrames(False)
            self.profile.scripts().insert(script_adblock)

        # 4. Инжекция скрипта обхода анти-бот детекции Auth ('This browser or app may not be secure' / Twitch Passport)
        # Запускается на этапе DocumentCreation ДО выполнения любых скриптов страницы
        auth_evasion_js = f"""
        (function() {{
            const host = ((window.location && window.location.hostname) || '').toLowerCase();
            const path = ((window.location && window.location.pathname) || '').toLowerCase();
            const isGoogleAuth = host.includes('accounts.google') || host.includes('accounts.youtube');
            const isTwitchAuth = host === 'passport.twitch.tv' || host === 'id.twitch.tv' || (host.includes('twitch.tv') && path.startsWith('/login'));
            if (isGoogleAuth || isTwitchAuth) {{
                const ffUA = '{FIREFOX_UA}';
                try {{
                    Object.defineProperty(navigator, 'userAgent', {{
                        get: function() {{ return ffUA; }},
                        configurable: true
                    }});
                    Object.defineProperty(navigator, 'appVersion', {{
                        get: function() {{ return '5.0 (Windows)'; }},
                        configurable: true
                    }});
                    Object.defineProperty(navigator, 'platform', {{
                        get: function() {{ return 'Win32'; }},
                        configurable: true
                    }});
                    Object.defineProperty(navigator, 'webdriver', {{
                        get: function() {{ return false; }},
                        configurable: true
                    }});
                    Object.defineProperty(navigator, 'userAgentData', {{
                        get: function() {{ return undefined; }},
                        configurable: true
                    }});
                    if (window.chrome) {{
                        try {{
                            delete window.chrome;
                        }} catch (e) {{}}
                    }}
                }} catch (e) {{
                    console.debug('[DuckDock] Auth evasion patch error:', e);
                }}
            }} else if (host.includes('twitch.tv')) {{
                try {{
                    Object.defineProperty(navigator, 'webdriver', {{
                        get: function() {{ return false; }},
                        configurable: true
                    }});
                    Object.defineProperty(navigator, 'userAgentData', {{
                        get: function() {{
                            return {{
                                brands: [
                                    {{ brand: 'Chromium', version: '136' }},
                                    {{ brand: 'Google Chrome', version: '136' }},
                                    {{ brand: 'Not.A/Brand', version: '99' }}
                                ],
                                mobile: false,
                                platform: 'Windows'
                            }};
                        }},
                        configurable: true
                    }});
                }} catch (e) {{}}
            }}
        }})();
        """
        script_evasion = QWebEngineScript()
        script_evasion.setName("DuckDock_Google_Auth_Evasion")
        script_evasion.setSourceCode(auth_evasion_js)
        script_evasion.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
        script_evasion.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
        script_evasion.setRunsOnSubFrames(True)
        self.profile.scripts().insert(script_evasion)

    def get_profile(self) -> Optional[QWebEngineProfile]:
        """Возвращает настроенный экземпляр QWebEngineProfile."""
        return self.profile

    def reload_cookies(self) -> None:
        """Запрашивает у Chromium CookieStore повторную выгрузку всех cookies."""
        if self.profile is not None:
            store = self.profile.cookieStore()
            if store is not None:
                print("[MediaAuth] WebProfileManager.reload_cookies() -> store.loadAllCookies()", flush=True)
                logger.info("[MediaAuth] reload_cookies() -> store.loadAllCookies()")
                store.loadAllCookies()
        else:
            print("[MediaAuth] WebProfileManager.reload_cookies() skipped: profile is None", flush=True)

    def set_adblock_enabled(self, enabled: bool) -> None:
        """Включает или отключает сетевой блокировщик AdBlockInterceptor."""
        if self.interceptor is not None:
            self.interceptor.set_enabled(enabled)

    def set_user_agent_mode(self, mode: str) -> None:
        """Переключает User-Agent профиля ('chrome' или 'firefox')."""
        self._user_agent_mode = "firefox" if mode == "firefox" else "chrome"
        if self.profile is not None:
            ua = FIREFOX_UA if self._user_agent_mode == "firefox" else DESKTOP_CHROME_UA
            self.profile.setHttpUserAgent(ua)

    def clear_http_cache(self) -> None:
        """Очищает дисковый HTTP-кэш профиля WebEngine."""
        if self.profile is not None:
            self.profile.clearHttpCache()

    def clear_cookies(self) -> None:
        """Удаляет все сохранённые cookies профиля WebEngine и кэш имён аккаунтов."""
        self._cookies.clear()
        self._account_names.clear()
        try:
            if self._accounts_file.exists():
                self._accounts_file.unlink()
        except Exception:
            pass
        if self.profile is not None:
            store = self.profile.cookieStore()
            if store is not None:
                store.deleteAllCookies()

    def _load_account_names(self) -> Dict[str, str]:
        try:
            if self._accounts_file.exists():
                data = json.loads(self._accounts_file.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    return {str(k): str(v) for k, v in data.items() if v}
        except Exception:
            pass
        return {}

    def _save_account_names(self) -> None:
        try:
            self._accounts_file.write_text(
                json.dumps(self._account_names, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except Exception:
            pass

    def set_account_name(self, service_id: str, account_name: str) -> None:
        """Сохраняет отображаемое имя/email авторизованного аккаунта для сервиса."""
        cleaned = (account_name or "").strip()
        if not cleaned:
            return
        if self._account_names.get(service_id) != cleaned:
            self._account_names[service_id] = cleaned
            self._save_account_names()

    def _on_cookie_added(self, cookie) -> None:
        try:
            raw_domain = cookie.domain()
            domain = (
                bytes(raw_domain).decode("utf-8", errors="ignore")
                if not isinstance(raw_domain, str)
                else raw_domain
            ).lower().lstrip(".")
            name = bytes(cookie.name()).decode("utf-8", errors="ignore")
            value = bytes(cookie.value()).decode("utf-8", errors="ignore")
            if domain and name:
                is_new = (domain, name) not in self._cookies
                self._cookies[(domain, name)] = value
                if is_new and any(k in domain for k in _LOGGED_COOKIE_DOMAINS):
                    print(f"[MediaAuth] cookieAdded: domain={domain} name={name} (total={len(self._cookies)})", flush=True)
        except Exception as exc:
            print(f"[MediaAuth] _on_cookie_added ERROR: {exc}", flush=True)

    def _on_cookie_removed(self, cookie) -> None:
        try:
            raw_domain = cookie.domain()
            domain = (
                bytes(raw_domain).decode("utf-8", errors="ignore")
                if not isinstance(raw_domain, str)
                else raw_domain
            ).lower().lstrip(".")
            name = bytes(cookie.name()).decode("utf-8", errors="ignore")
            self._cookies.pop((domain, name), None)
            if any(k in domain for k in _LOGGED_COOKIE_DOMAINS):
                print(f"[MediaAuth] cookieRemoved: domain={domain} name={name} (total={len(self._cookies)})", flush=True)
        except Exception as exc:
            print(f"[MediaAuth] _on_cookie_removed ERROR: {exc}", flush=True)

    def get_account_status(
        self,
        service_id: str,
        service_url: Optional[str] = None,
    ) -> Dict[str, object]:
        """
        Возвращает состояние авторизации для сервиса ('youtube', 'twitch', 'yandex_music'
        или пользовательского сервиса по домену service_url):
        authenticated (bool), account (str), cookie_count (int).
        """
        rules = {
            "youtube": (
                ("google.com", "youtube.com"),
                {
                    "SID",
                    "HSID",
                    "SSID",
                    "APISID",
                    "SAPISID",
                    "SIDCC",
                    "__Secure-1PSID",
                    "__Secure-3PSID",
                    "__Secure-1PSIDCC",
                    "__Secure-3PSIDCC",
                    "LOGIN_INFO",
                },
                None,
            ),
            "twitch": (
                ("twitch.tv",),
                {"auth-token", "persistent", "login"},
                "login",
            ),
            "yandex_music": (
                ("yandex.ru", "yandex.com"),
                {"Session_id", "sessionid2", "yandex_login", "L"},
                "yandex_login",
            ),
            "vk_video": (
                ("vkvideo.ru", "vk.com", "id.vk.com"),
                {
                    "remixsid",
                    "remixsid6",
                    "remixnsid",
                    "remixdsid",
                },
                None,
            ),
        }
        if service_id in rules:
            domains, auth_names, account_cookie = rules[service_id]
            matched_cookies = [
                (d, n, v)
                for (d, n), v in self._cookies.items()
                if any(d == dom or d.endswith("." + dom) for dom in domains)
            ]
            has_auth_cookie = any(n in auth_names for _, n, _ in matched_cookies)
        else:
            host = (urlparse(service_url or "").hostname or "").lower().lstrip(".")
            if host.startswith("www."):
                host = host[4:]
            matched_cookies = [
                (d, n, v)
                for (d, n), v in self._cookies.items()
                if host and (d == host or d.endswith("." + host))
            ]
            has_auth_cookie = len(matched_cookies) > 0
            account_cookie = None

        account = self._account_names.get(service_id, "")
        if not account and account_cookie:
            for _, n, v in matched_cookies:
                if n == account_cookie and v:
                    account = v
                    break
        is_auth = has_auth_cookie or bool(account)
        return {
            "service_id": service_id,
            "authenticated": is_auth,
            "account": account,
            "cookie_count": len(matched_cookies),
        }

    def get_all_account_statuses(self) -> Dict[str, Dict[str, object]]:
        """Возвращает статусы авторизации по всем поддерживаемым сервисам."""
        return {
            svc_id: self.get_account_status(svc_id)
            for svc_id in ("youtube", "twitch")
        }


__all__ = [
    "WebProfileManager",
    "MAX_DISK_CACHE_BYTES",
    "handle_trusted_certificate_error",
]
