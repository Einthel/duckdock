"""
Сенсорный аудиомикшер DuckDock (Windows Core Audio Mixer).
Оптимизирован для тач-управления на 7" экране (800x600 / 1024x600).
Все элементы управления имеют Qt.NoFocus для сохранения фокуса на основном мониторе.
"""
import re
from typing import Dict, Optional

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame,
    QPushButton, QScrollArea, QFileIconProvider
)
from PySide6.QtCore import Qt, QTimer, QFileInfo

from core.event_bus import bus
from core.i18n import t, tp
from core.theme import (
    ACCENT_BLUE,
    ACCENT_BLUE_GLOW,
    ACCENT_BLUE_LIGHT,
    ACCENT_CYAN,
    BORDER_HOVER,
    BORDER_SURFACE_1,
    BORDER_SURFACE_2,
    RADIUS_LG,
    RADIUS_MD,
    STATUS_DANGER,
    STATUS_DANGER_DARK,
    SURFACE_0_CANVAS,
    SURFACE_2_CARD,
    SURFACE_3_HOVER,
    TEXT_MUTED_SUBTLE,
    TEXT_PRIMARY_HIGH,
    TEXT_SECONDARY_MED,
    TEXT_SLOT_INDEX,
    TOUCH_MIN_SIZE,
    apply_touch_scroll,
)
from core.ui_base import TouchModuleView
from modules.audio.models import APP_FRIENDLY_NAMES, AudioSessionInfo
from modules.audio.service import AudioManager
from core.config_schema import AudioConfig, load_config
from core.widgets.touch_slider import TouchSlider

AUDIO_QSS = f"""
AudioView {{
    background-color: {SURFACE_0_CANVAS};
}}

QLabel#audio_title {{
    color: {TEXT_PRIMARY_HIGH};
    font-size: 16px;
    font-weight: bold;
    background: transparent;
}}

QLabel#audio_device {{
    color: {TEXT_MUTED_SUBTLE};
    font-size: 12px;
    background: transparent;
}}

QLabel#audio_master_vol {{
    color: {ACCENT_CYAN};
    font-size: 20px;
    font-weight: bold;
    background: transparent;
}}

QFrame.audio-master-card {{
    background-color: {SURFACE_2_CARD};
    border: 1px solid {BORDER_SURFACE_2};
    border-radius: {RADIUS_LG}px;
    padding: 12px 16px;
}}

QFrame.audio-session-card {{
    background-color: {SURFACE_2_CARD};
    border: 1px solid {BORDER_SURFACE_1};
    border-radius: {RADIUS_LG}px;
    padding: 8px 14px;
}}

QLabel.section-header {{
    color: {TEXT_SECONDARY_MED};
    font-size: 13px;
    font-weight: bold;
    letter-spacing: 1px;
    text-transform: uppercase;
}}

QLabel.card-title {{
    color: {TEXT_PRIMARY_HIGH};
    font-size: 14px;
    font-weight: bold;
}}

QLabel.card-subtitle {{
    color: {TEXT_MUTED_SUBTLE};
    font-size: 11px;
}}

QLabel.vol-badge {{
    color: {ACCENT_CYAN};
    font-size: 15px;
    font-weight: bold;
    min-width: 44px;
    text-align: right;
}}

QPushButton.mute-btn {{
    background-color: {SURFACE_2_CARD};
    color: {TEXT_SECONDARY_MED};
    border: 1px solid {BORDER_HOVER};
    border-radius: {RADIUS_MD}px;
    font-size: 18px;
    min-width: 52px;
    max-width: 52px;
    min-height: {TOUCH_MIN_SIZE}px;
    max-height: {TOUCH_MIN_SIZE}px;
}}

QPushButton.mute-btn:pressed {{
    background-color: {SURFACE_3_HOVER};
    border-color: {ACCENT_BLUE_LIGHT};
    color: #ffffff;
}}

QPushButton.mute-btn[muted="true"] {{
    background-color: {STATUS_DANGER_DARK};
    color: #ffffff;
    border-color: {STATUS_DANGER};
}}

QPushButton.master-mute-btn {{
    background-color: {SURFACE_2_CARD};
    color: {ACCENT_CYAN};
    border: 1px solid {BORDER_HOVER};
    border-radius: {RADIUS_MD}px;
    font-size: 15px;
    font-weight: bold;
    min-width: 90px;
    min-height: {TOUCH_MIN_SIZE}px;
    padding: 0 10px;
}}

QPushButton.master-mute-btn:pressed {{
    background-color: {SURFACE_3_HOVER};
    border-color: {ACCENT_CYAN};
}}

QPushButton.master-mute-btn[muted="true"] {{
    background-color: {STATUS_DANGER_DARK};
    color: #ffffff;
    border-color: {STATUS_DANGER};
}}

QPushButton.refresh-btn {{
    background-color: {SURFACE_2_CARD};
    color: {TEXT_SECONDARY_MED};
    border: 1px solid {BORDER_HOVER};
    border-radius: {RADIUS_MD}px;
    font-size: 14px;
    padding: 4px 12px;
    min-width: {TOUCH_MIN_SIZE}px;
    min-height: {TOUCH_MIN_SIZE}px;
}}

QPushButton.refresh-btn:pressed {{
    background-color: {SURFACE_3_HOVER};
    color: {TEXT_PRIMARY_HIGH};
    border-color: {ACCENT_CYAN};
}}

/* Стилизация сенсорных слайдеров (TouchSlider) */
QSlider::groove:horizontal {{
    background: {SURFACE_2_CARD};
    height: 10px;
    border-radius: 5px;
}}

QSlider::sub-page:horizontal {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {ACCENT_BLUE}, stop:1 {ACCENT_CYAN});
    height: 10px;
    border-radius: 5px;
}}

QSlider::sub-page:horizontal:disabled {{
    background: {TEXT_SLOT_INDEX};
}}

QSlider::handle:horizontal {{
    background: #ffffff;
    border: 3px solid {ACCENT_CYAN};
    width: 26px;
    margin-top: -8px;
    margin-bottom: -8px;
    border-radius: 13px;
}}

QSlider::handle:horizontal:pressed {{
    background: {TEXT_PRIMARY_HIGH};
    border-color: {ACCENT_BLUE_GLOW};
    width: 28px;
    margin-top: -9px;
    margin-bottom: -9px;
    border-radius: 14px;
}}

QScrollArea {{
    background: transparent;
    border: none;
}}
"""


class SessionCardWidget(QFrame):
    """Карточка отдельной аудиосессии приложения."""

    def __init__(self, session: AudioSessionInfo, icon_provider: QFileIconProvider, parent=None):
        super().__init__(parent)
        self.session = session
        self.icon_provider = icon_provider
        self.pid = session.pid

        self.setProperty("class", "audio-session-card")
        self.setFixedHeight(68)
        self._init_ui()

    def _init_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(12)

        # 1. Иконка приложения
        self.lbl_icon = QLabel()
        self.lbl_icon.setFixedSize(36, 36)
        self.lbl_icon.setAlignment(Qt.AlignCenter)
        self._update_icon()
        layout.addWidget(self.lbl_icon)

        # 2. Имя и описание приложения (фиксированная колонка)
        info_layout = QVBoxLayout()
        info_layout.setSpacing(2)
        info_layout.setAlignment(Qt.AlignVCenter)

        self.lbl_name = QLabel(self.session.name)
        self.lbl_name.setProperty("class", "card-title")
        info_layout.addWidget(self.lbl_name)

        sub_info = self.session.process_name if self.session.pid != 0 else t("audio.sessions.system_sounds")
        self.lbl_sub = QLabel(sub_info)
        self.lbl_sub.setProperty("class", "card-subtitle")
        info_layout.addWidget(self.lbl_sub)

        # Фиксированная ширина колонки имени для ровной сетки
        info_container = QWidget()
        info_container.setLayout(info_layout)
        info_container.setFixedWidth(160)
        layout.addWidget(info_container)

        # 3. Сенсорный слайдер громкости
        self.slider = TouchSlider(Qt.Horizontal)
        self.slider.setRange(0, 100)
        self.slider.setValue(int(round(self.session.volume * 100)))
        self.slider.setFixedHeight(40)
        layout.addWidget(self.slider, stretch=1)

        # 4. Процент громкости (Badge)
        self.lbl_vol = QLabel(f"{int(round(self.session.volume * 100))}%")
        self.lbl_vol.setProperty("class", "vol-badge")
        self.lbl_vol.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        layout.addWidget(self.lbl_vol)

        # 5. Тач-кнопка Mute (52x44 px)
        self.btn_mute = QPushButton("🔇" if self.session.is_muted else "🔊")
        self.btn_mute.setProperty("class", "mute-btn")
        self.btn_mute.setProperty("muted", "true" if self.session.is_muted else "false")
        self.btn_mute.setFocusPolicy(Qt.NoFocus)
        layout.addWidget(self.btn_mute)

    def _update_icon(self):
        """Извлечение реальной иконки .exe или установка системной заглушки."""
        if self.session.exe_path:
            try:
                info = QFileInfo(self.session.exe_path)
                icon = self.icon_provider.icon(info)
                if not icon.isNull():
                    self.lbl_icon.setPixmap(icon.pixmap(32, 32))
                    return
            except Exception:
                pass

        # Фолбэк на эмодзи-заглушки
        if self.session.pid == 0:
            self.lbl_icon.setText("⚙️")
        else:
            self.lbl_icon.setText("🎵")
        self.lbl_icon.setStyleSheet("font-size: 20px;")

    def update_state(self, session: AudioSessionInfo):
        """Обновление состояния без пересоздания виджета."""
        self.session = session
        if not self.slider.isSliderDown():
            vol_val = int(round(session.volume * 100))
            self.slider.setValue(vol_val)
            self.lbl_vol.setText(f"{vol_val}%")

        self.btn_mute.setText("🔇" if session.is_muted else "🔊")
        self.btn_mute.setProperty("muted", "true" if session.is_muted else "false")
        self.btn_mute.style().unpolish(self.btn_mute)
        self.btn_mute.style().polish(self.btn_mute)

    def retranslate_ui(self) -> None:
        """Обновление локализованных надписей сессии."""
        if self.session.pid == 0:
            self.lbl_sub.setText(t("audio.sessions.system_sounds"))


class AudioMixerView(TouchModuleView):
    """
    Полнофункциональный сенсорный экран управления аудиосистемой Windows.
    Включает Master Volume и список активных сессий приложений.
    Гарантирует инвариант Stealth Focus через наследование от TouchModuleView.
    """

    def __init__(self, parent=None, audio_manager: Optional[AudioManager] = None):
        super().__init__(parent)
        self.audio_manager = audio_manager if audio_manager is not None else AudioManager()
        self.icon_provider = QFileIconProvider()
        self._session_cards: Dict[Optional[int], SessionCardWidget] = {}
        self._audio_config: AudioConfig = load_config().audio

        self.setStyleSheet(AUDIO_QSS)
        self._init_ui()
        self._refresh_master()
        self._refresh_sessions(force_rebuild=True)

        # Подписка на изменение системного устройства воспроизведения
        self._eventbus_connected = False
        self._subscribe_eventbus()

        # Фоновый таймер периодического опроса аудиосессий (раз в 1.5 сек)
        self.poll_timer = QTimer(self)
        self.poll_timer.setInterval(1500)
        self.poll_timer.timeout.connect(self._on_poll_tick)
        self.poll_timer.start()

    def _init_ui(self):
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(16, 14, 16, 14)
        root_layout.setSpacing(12)

        # --- 1. Шапка экрана ---
        header_layout = QHBoxLayout()
        title_box = QVBoxLayout()
        title_box.setSpacing(2)

        self.lbl_title = QLabel(t("audio.header.title"))
        self.lbl_title.setObjectName("audio_title")
        title_box.addWidget(self.lbl_title)

        self.lbl_device = QLabel(self.audio_manager.get_master_device_name())
        self.lbl_device.setObjectName("audio_device")
        title_box.addWidget(self.lbl_device)
        header_layout.addLayout(title_box)

        header_layout.addStretch()

        current_dev = self.audio_manager.get_master_device_name()
        self.btn_switch_device = QPushButton(self._format_device_button_text(current_dev))
        self.btn_switch_device.setProperty("class", "refresh-btn")
        self.btn_switch_device.setFixedHeight(TOUCH_MIN_SIZE)
        self.btn_switch_device.setMinimumWidth(140)
        self.btn_switch_device.setFocusPolicy(Qt.NoFocus)
        self.btn_switch_device.clicked.connect(self._on_switch_device_clicked)
        header_layout.addWidget(self.btn_switch_device)

        self.btn_refresh = QPushButton("🔄 " + t("audio.actions.refresh"))
        self.btn_refresh.setProperty("class", "refresh-btn")
        self.btn_refresh.setMinimumSize(TOUCH_MIN_SIZE, TOUCH_MIN_SIZE)
        self.btn_refresh.setFocusPolicy(Qt.NoFocus)
        self.btn_refresh.clicked.connect(lambda: self._refresh_sessions(force_rebuild=True))
        header_layout.addWidget(self.btn_refresh)

        root_layout.addLayout(header_layout)

        # --- 2. Карточка Master Volume ---
        master_card = QFrame()
        master_card.setProperty("class", "audio-master-card")
        m_layout = QVBoxLayout(master_card)
        m_layout.setSpacing(8)

        m_header = QHBoxLayout()
        self.lbl_m_title = QLabel(f"🔊 {t('audio.master.section_title')}")
        self.lbl_m_title.setProperty("class", "section-header")
        m_header.addWidget(self.lbl_m_title)
        m_header.addStretch()

        self.lbl_master_vol = QLabel("100%")
        self.lbl_master_vol.setObjectName("audio_master_vol")
        m_header.addWidget(self.lbl_master_vol)
        m_layout.addLayout(m_header)

        m_controls = QHBoxLayout()
        m_controls.setSpacing(14)

        self.master_slider = TouchSlider(Qt.Horizontal)
        self.master_slider.setRange(0, 100)
        self.master_slider.setFixedHeight(40)
        self.master_slider.valueChanged.connect(self._on_master_slider_changed)
        m_controls.addWidget(self.master_slider, stretch=1)

        self.btn_master_mute = QPushButton(f"🔊 {t('audio.master.mute_inactive')}")
        self.btn_master_mute.setProperty("class", "master-mute-btn")
        self.btn_master_mute.setFocusPolicy(Qt.NoFocus)
        self.btn_master_mute.clicked.connect(self._on_master_mute_clicked)
        m_controls.addWidget(self.btn_master_mute)

        m_layout.addLayout(m_controls)
        root_layout.addWidget(master_card)

        # --- 3. Список аудиосессий приложений с тач-скроллом ---
        self.lbl_apps = QLabel(f"🎵 {t('audio.sessions.section_title')}")
        self.lbl_apps.setProperty("class", "section-header")
        root_layout.addWidget(self.lbl_apps)

        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        apply_touch_scroll(self.scroll_area)

        self.sessions_container = QWidget()
        self.sessions_layout = QVBoxLayout(self.sessions_container)
        self.sessions_layout.setContentsMargins(0, 0, 4, 0)
        self.sessions_layout.setSpacing(8)
        self.sessions_layout.setAlignment(Qt.AlignTop)

        self.scroll_area.setWidget(self.sessions_container)
        root_layout.addWidget(self.scroll_area, stretch=1)

        self.retranslate_ui()

    def _refresh_master(self):
        """Чтение актуального состояния общей громкости."""
        vol = self.audio_manager.get_master_volume()
        muted = self.audio_manager.is_master_muted()

        vol_pct = int(round(vol * 100))
        self.master_slider.blockSignals(True)
        self.master_slider.setValue(vol_pct)
        self.master_slider.blockSignals(False)

        self.lbl_master_vol.setText(f"{vol_pct}%")
        mute_txt = t("audio.master.mute_active") if muted else t("audio.master.mute_inactive")
        icon = "🔇" if muted else "🔊"
        self.btn_master_mute.setText(f"{icon} {mute_txt}")
        self.btn_master_mute.setProperty("muted", "true" if muted else "false")
        self.btn_master_mute.style().unpolish(self.btn_master_mute)
        self.btn_master_mute.style().polish(self.btn_master_mute)

    def _refresh_sessions(self, force_rebuild=False):
        """Обновление списка аудиосессий приложений."""
        hidden_set = {p.lower() for p in self._audio_config.hidden_process_names}
        sessions = [
            s for s in self.audio_manager.get_sessions()
            if (s.process_name or "").lower() not in hidden_set
        ]
        current_pids = {s.pid for s in sessions}

        if force_rebuild:
            # Очищаем все карточки
            for card in self._session_cards.values():
                card.setParent(None)
                card.deleteLater()
            self._session_cards.clear()

        # Удаляем закрытые процессы
        dead_pids = set(self._session_cards.keys()) - current_pids
        for pid in dead_pids:
            card = self._session_cards.pop(pid)
            card.setParent(None)
            card.deleteLater()

        # Добавляем или обновляем сессии
        for session in sessions:
            if session.pid in self._session_cards:
                self._session_cards[session.pid].update_state(session)
            else:
                card = SessionCardWidget(session, self.icon_provider, self.sessions_container)
                self._bind_card_events(card)
                self.sessions_layout.addWidget(card)
                self._session_cards[session.pid] = card

    def _bind_card_events(self, card: SessionCardWidget):
        """Подключение обработчиков сенсорных событий карточки."""
        pid = card.pid
        card.slider.valueChanged.connect(lambda val, p=pid: self._on_session_slider_changed(p, val))
        card.btn_mute.clicked.connect(lambda _, p=pid: self._on_session_mute_clicked(p))

    def _on_poll_tick(self):
        """Периодический тик фонового обновления (проверяем изменения без пересоздания UI)."""
        if not self.master_slider.isSliderDown():
            self._refresh_master()
        self._refresh_sessions(force_rebuild=False)

    def _on_master_slider_changed(self, value: int):
        """Слот реакции на перетаскивание мастер-слайдера."""
        vol = value / 100.0
        self.lbl_master_vol.setText(f"{value}%")
        self.audio_manager.set_master_volume(vol)
        bus.master_volume_changed.emit(vol, self.audio_manager.is_master_muted())

    def _on_master_mute_clicked(self):
        """Слот кнопки отключения общего звука."""
        new_state = self.audio_manager.toggle_master_mute()
        mute_txt = t("audio.master.mute_active") if new_state else t("audio.master.mute_inactive")
        icon = "🔇" if new_state else "🔊"
        self.btn_master_mute.setText(f"{icon} {mute_txt}")
        self.btn_master_mute.setProperty("muted", "true" if new_state else "false")
        self.btn_master_mute.style().unpolish(self.btn_master_mute)
        self.btn_master_mute.style().polish(self.btn_master_mute)
        bus.master_volume_changed.emit(self.audio_manager.get_master_volume(), new_state)

    def _on_session_slider_changed(self, pid: Optional[int], value: int):
        """Слот изменения слайдера сессии."""
        if pid not in self._session_cards:
            return
        card = self._session_cards[pid]
        card.lbl_vol.setText(f"{value}%")
        vol = value / 100.0
        self.audio_manager.set_session_volume(pid, vol)
        bus.session_volume_changed.emit(pid or 0, vol, card.session.is_muted)

    def _on_session_mute_clicked(self, pid: Optional[int]):
        """Слот кнопки mute сессии."""
        if pid not in self._session_cards:
            return
        card = self._session_cards[pid]
        new_mute = self.audio_manager.toggle_session_mute(pid)
        card.session.is_muted = new_mute
        card.btn_mute.setText("🔇" if new_mute else "🔊")
        card.btn_mute.setProperty("muted", "true" if new_mute else "false")
        card.btn_mute.style().unpolish(card.btn_mute)
        card.btn_mute.style().polish(card.btn_mute)
        bus.session_volume_changed.emit(pid or 0, card.slider.value() / 100.0, new_mute)

    def _format_device_button_text(self, device_name: str) -> str:
        """Формирование подписи кнопки с адаптивной иконкой наушников/динамиков."""
        is_headphones = any(k in (device_name or "").lower() for k in ["наушники", "headphone", "headset"])
        icon = "🎧" if is_headphones else "🔊"
        clean_name = device_name or t("audio.device.default_output")
        return f"{icon} {clean_name}"

    def retranslate_ui(self) -> None:
        """Обновление всех текстовых элементов интерфейса при смене языка."""
        if hasattr(self, "lbl_title"):
            self.lbl_title.setText(t("audio.header.title"))
        if hasattr(self, "lbl_m_title"):
            self.lbl_m_title.setText(f"🔊 {t('audio.master.section_title')}")
        if hasattr(self, "lbl_apps"):
            self.lbl_apps.setText(f"🎵 {t('audio.sessions.section_title')}")
            self.lbl_apps.setToolTip(tp("audio.sessions.count", count=len(self._session_cards)))
        if hasattr(self, "btn_refresh"):
            self.btn_refresh.setText("🔄 " + t("audio.actions.refresh").lstrip("🔄 "))
        if hasattr(self, "btn_switch_device"):
            current_dev = self.audio_manager.get_master_device_name()
            self.btn_switch_device.setText(self._format_device_button_text(current_dev))
        if hasattr(self, "btn_master_mute"):
            muted = self.audio_manager.is_master_muted()
            mute_txt = t("audio.master.mute_active") if muted else t("audio.master.mute_inactive")
            icon = "🔇" if muted else "🔊"
            self.btn_master_mute.setText(f"{icon} {mute_txt}")
        for card in self._session_cards.values():
            card.retranslate_ui()

    def _toggle_by_quick_ids(self):
        """Переключает устройство строго по quick_toggle_device_ids, если активно >= 2 кандидатов."""
        quick_ids = self._audio_config.quick_toggle_device_ids
        if not quick_ids:
            return None
        devices = self.audio_manager.get_playback_devices()
        candidates = [d for d in devices if d.id in quick_ids]
        if len(candidates) < 2:
            return None
        curr_idx = next((i for i, d in enumerate(candidates) if d.is_default), -1)
        next_dev = candidates[(curr_idx + 1) % len(candidates)]
        if self.audio_manager.set_default_playback_device(next_dev.id):
            return next_dev
        return None

    def _on_switch_device_clicked(self) -> None:
        """Переключение устройства воспроизведения между целевыми устройствами."""
        if self._toggle_by_quick_ids() is not None:
            return
        self.audio_manager.toggle_playback_device(["Наушники", "Динамики"])

    def _on_audio_config_updated(self, audio_data: dict) -> None:
        """Реакция на обновление AudioConfig из SettingsCenter."""
        try:
            self._audio_config = AudioConfig.model_validate(audio_data)
        except Exception:
            return
        self._refresh_sessions(force_rebuild=True)

    def _on_playback_device_changed(self, device_name: str, device_id: str) -> None:
        """Слот реакции на смену устройства вывода по шине событий."""
        self.lbl_device.setText(device_name)
        if hasattr(self, "btn_switch_device"):
            self.btn_switch_device.setText(self._format_device_button_text(device_name))
        self._refresh_master()
        self._refresh_sessions(force_rebuild=True)

    def _on_audio_command_requested(self, payload: dict) -> None:
        """Обработчик команд управления аудио от других модулей (через EventBus)."""
        if not isinstance(payload, dict):
            return
        result = payload.get("result")
        cmd = payload.get("command")
        target = payload.get("target")

        if cmd == "sync_status":
            try:
                dev_name = self.audio_manager.get_master_device_name()
                dev_id = self.audio_manager.get_default_playback_device_id() or ""
                bus.playback_device_changed.emit(dev_name, dev_id)
                bus.mic_mute_changed.emit(self.audio_manager.is_mic_muted())
                if isinstance(result, dict):
                    result.update({"handled": True, "ok": True})
            except Exception as exc:
                if isinstance(result, dict):
                    result.update({"handled": True, "ok": False, "error": str(exc)})
            return

        if target == "media_session":
            self._handle_media_session_command(payload, cmd, result)
            return

        if not isinstance(result, dict):
            return

        try:
            if target == "mic":
                is_muted = self.audio_manager.toggle_mic_mute()
                result.update({"handled": True, "ok": True, "is_muted": is_muted})
            elif target == "master":
                if cmd == "toggle_mute":
                    is_muted = self.audio_manager.toggle_master_mute()
                    result.update({"handled": True, "ok": True, "is_muted": is_muted})
                elif cmd in ("volume_up", "volume_down"):
                    step = abs(int(payload.get("step_percent", 5)))
                    delta = step if cmd == "volume_up" else -step
                    cur_vol = float(self.audio_manager.get_master_volume())
                    new_vol = max(0.0, min(1.0, cur_vol + delta / 100.0))
                    self.audio_manager.set_master_volume(new_vol)
                    result.update({"handled": True, "ok": True, "percent": int(round(new_vol * 100))})
            elif target == "device":
                if cmd == "set_device":
                    dev_id = payload.get("target_device_id") or ""
                    ok = bool(dev_id and self.audio_manager.set_default_playback_device(dev_id))
                    result.update({"handled": True, "ok": ok})
                else:
                    explicit_devices = payload.get("devices")
                    dev = None
                    if not explicit_devices:
                        dev = self._toggle_by_quick_ids()
                    if dev is None:
                        devices = explicit_devices or ["Наушники", "Динамики"]
                        dev = self.audio_manager.toggle_playback_device(devices)
                    result.update(
                        {
                            "handled": True,
                            "ok": dev is not None,
                            "device_name": dev.name if dev is not None else None,
                        }
                    )
            elif target == "focus_app":
                pid = payload.get("pid")
                sessions = self.audio_manager.get_sessions() if pid else []
                matched = next((s for s in sessions if s.pid == pid), None)
                if matched is not None:
                    if cmd == "toggle_mute":
                        is_m = self.audio_manager.toggle_session_mute(pid)
                        result.update({"handled": True, "ok": True, "is_muted": is_m})
                    elif cmd in ("volume_up", "volume_down"):
                        step = abs(int(payload.get("step_percent", 5)))
                        delta = (step if cmd == "volume_up" else -step) / 100.0
                        new_vol = max(0.0, min(1.0, float(matched.volume) + delta))
                        self.audio_manager.set_session_volume(pid, new_vol)
                        result.update({"handled": True, "ok": True, "percent": int(round(new_vol * 100))})
                else:
                    if cmd == "toggle_mute":
                        is_m = self.audio_manager.toggle_master_mute()
                        result.update({"handled": True, "ok": True, "is_muted": is_m})
                    elif cmd in ("volume_up", "volume_down"):
                        step = abs(int(payload.get("step_percent", 5)))
                        delta = (step if cmd == "volume_up" else -step) / 100.0
                        new_vol = max(0.0, min(1.0, float(self.audio_manager.get_master_volume()) + delta))
                        self.audio_manager.set_master_volume(new_vol)
                        result.update({"handled": True, "ok": True, "percent": int(round(new_vol * 100))})
        except Exception as exc:
            result.update({"handled": True, "ok": False, "error": str(exc)})

    _MEDIA_APP_ALIASES: Dict[str, tuple[str, ...]] = {
        "яндексмузыка": ("yandexmusic", "yandex"),
        "yandexmusic": ("яндексмузыка",),
        "ruyandexdesktopmusic": ("yandexmusic", "яндексмузыка"),
        "яндексбраузер": ("yandexbrowser", "browser"),
        "yandexbrowser": ("яндексбраузер", "browser"),
    }

    @staticmethod
    def _normalize_app_token(raw: str) -> str:
        """Нормализует имя процесса или приложения для нечеткого сопоставления."""
        s = (raw or "").strip().lower()
        if s.endswith(".exe"):
            s = s[:-4]
        return re.sub(r"[\s._-]+", "", s)

    def _find_media_session(
        self, source_app: str, app_id: str = ""
    ) -> Optional[AudioSessionInfo]:
        """Ищет активную аудиосессию по source_app/app_id с нечетким матчингом."""
        queries: list[str] = []
        for raw in (source_app, app_id):
            if not raw:
                continue
            parts = [raw]
            if "!" in raw:
                parts.extend(raw.split("!"))
            for part in parts:
                norm = self._normalize_app_token(part)
                if norm and norm not in queries:
                    queries.append(norm)
                    for alias in self._MEDIA_APP_ALIASES.get(norm, ()):
                        if alias not in queries:
                            queries.append(alias)

        if not queries:
            return None

        sessions = [s for s in self.audio_manager.get_sessions() if s.pid]
        if not sessions:
            return None

        def _session_tokens(s: AudioSessionInfo) -> list[str]:
            tokens: list[str] = []
            proc_low = (s.process_name or "").lower()
            friendly = APP_FRIENDLY_NAMES.get(proc_low, "")
            for candidate in (s.name, s.process_name, friendly):
                norm = self._normalize_app_token(candidate)
                if norm and norm not in tokens:
                    tokens.append(norm)
            return tokens

        session_token_map = [(s, _session_tokens(s)) for s in sessions]

        # 1. Точное совпадение нормализованных токенов
        for q in queries:
            for s, tokens in session_token_map:
                if q in tokens:
                    return s

        # 2. Совпадение по подстроке (длина >= 3)
        for q in queries:
            if len(q) < 3:
                continue
            for s, tokens in session_token_map:
                if any(q in tok or tok in q for tok in tokens if len(tok) >= 3):
                    return s

        return None

    def _handle_media_session_command(
        self,
        payload: dict,
        cmd: Optional[str],
        result: Optional[dict],
    ) -> None:
        """Обрабатывает команды громкости медиа-сессии (set_volume, toggle_mute, get_volume)."""
        try:
            source_app = str(payload.get("source_app") or "")
            app_id = str(payload.get("app_id") or "")
            matched = self._find_media_session(source_app, app_id)
            fallback = matched is None

            if cmd == "get_volume":
                if matched is not None:
                    vol = float(matched.volume)
                    is_muted = bool(matched.is_muted)
                else:
                    vol = float(self.audio_manager.get_master_volume())
                    is_muted = bool(self.audio_manager.is_master_muted())
            elif cmd == "set_volume":
                vol = max(0.0, min(1.0, float(payload.get("level", 1.0))))
                if matched is not None:
                    self.audio_manager.set_session_volume(matched.pid, vol)
                    is_muted = bool(matched.is_muted)
                else:
                    self.audio_manager.set_master_volume(vol)
                    is_muted = bool(self.audio_manager.is_master_muted())
            elif cmd == "toggle_mute":
                if matched is not None:
                    is_muted = bool(self.audio_manager.toggle_session_mute(matched.pid))
                    vol = float(matched.volume)
                else:
                    is_muted = bool(self.audio_manager.toggle_master_mute())
                    vol = float(self.audio_manager.get_master_volume())
            else:
                if isinstance(result, dict):
                    result.update({"handled": False, "ok": False, "error": f"Unknown command: {cmd}"})
                return

            bus.media_session_volume_changed.emit(vol, is_muted)
            if isinstance(result, dict):
                result.update(
                    {
                        "handled": True,
                        "ok": True,
                        "level": vol,
                        "percent": int(round(vol * 100)),
                        "is_muted": is_muted,
                        "fallback": fallback,
                    }
                )
        except Exception as exc:
            if isinstance(result, dict):
                result.update({"handled": True, "ok": False, "error": str(exc)})

    def _subscribe_eventbus(self) -> None:
        """Безопасная подписка на сигналы EventBus."""
        if getattr(self, "_eventbus_connected", False):
            return
        try:
            bus.playback_device_changed.connect(self._on_playback_device_changed)
            bus.audio_config_updated.connect(self._on_audio_config_updated)
            bus.audio_command_requested.connect(self._on_audio_command_requested)
            self._eventbus_connected = True
        except Exception:
            pass

    def cleanup(self) -> None:
        """Освобождение таймеров и безопасная отписка от EventBus."""
        if hasattr(self, "poll_timer") and self.poll_timer.isActive():
            self.poll_timer.stop()
        if getattr(self, "_eventbus_connected", False):
            import warnings
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", category=RuntimeWarning)
                try:
                    bus.playback_device_changed.disconnect(self._on_playback_device_changed)
                except Exception:
                    pass
                try:
                    bus.audio_config_updated.disconnect(self._on_audio_config_updated)
                except Exception:
                    pass
                try:
                    bus.audio_command_requested.disconnect(self._on_audio_command_requested)
                except Exception:
                    pass
            self._eventbus_connected = False
        super().cleanup()

    def closeEvent(self, event) -> None:
        self.cleanup()
        super().closeEvent(event)


__all__ = [
    "TouchSlider",
    "SessionCardWidget",
    "AudioMixerView",
    "AUDIO_QSS",
]
