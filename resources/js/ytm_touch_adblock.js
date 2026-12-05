/**
 * DuckDock YouTube / YouTube Music Touch AdBlock & Inactivity Bypass.
 * Изолирован по hostname.includes('youtube.com'), чтобы не вмешиваться в DOM Twitch и других сервисов.
 */
(function () {
    'use strict';

    const host = ((window.location && window.location.hostname) || '').toLowerCase();
    if (!host.includes('youtube.com')) {
        return;
    }

    if (window.__duckdock_adblock_initialized) return;
    window.__duckdock_adblock_initialized = true;

    console.log('[DuckDock] YouTube Touch AdBlock initialized.');

    // Подавление рекламы и авто-скип (только для YouTube / YouTube Music)
    function handleAdBypass() {
        const adShowing = document.querySelector('.ad-showing, .ad-interrupting, .video-ads.ytp-ad-module');
        const video = document.querySelector('video');

        if (video) {
            if (adShowing) {
                try {
                    video.muted = true;
                    video.playbackRate = 16.0;
                    if (Number.isFinite(video.duration) && video.duration > 0) {
                        video.currentTime = video.duration;
                    }
                } catch (e) {
                    console.debug('[DuckDock] Ad fast-forward exception:', e);
                }
            }

            const skipButtons = [
                '.ytp-ad-skip-button',
                '.ytp-ad-skip-button-modern',
                '.videoAdUiSkipButton',
                '.ytp-skip-ad-button',
                'button.ytp-ad-skip-button-modern',
                '.ytp-ad-skip-button-container button'
            ];
            for (const selector of skipButtons) {
                const btn = document.querySelector(selector);
                if (btn && typeof btn.click === 'function') {
                    btn.click();
                }
            }
        }

        // Удаление промо-баннеров и модальных окон премиума
        const promos = document.querySelectorAll(
            'ytmusic-mealbar-promo-renderer, ytmusic-upsell-dialog-renderer, ytd-mealbar-promo-renderer'
        );
        promos.forEach(el => el.remove());

        // Подтверждение диалога "Вы еще смотрите?" / Inactivity prompt
        const youThere = document.querySelector('ytmusic-you-there-renderer');
        if (youThere) {
            const confirmBtn = youThere.querySelector('button, yt-button-renderer');
            if (confirmBtn && typeof confirmBtn.click === 'function') {
                confirmBtn.click();
            } else {
                youThere.remove();
            }
        }
    }

    setInterval(handleAdBypass, 300);

    const observer = new MutationObserver(() => {
        handleAdBypass();
    });

    if (document.body) {
        observer.observe(document.body, { childList: true, subtree: true });
    } else {
        document.addEventListener('DOMContentLoaded', () => {
            if (document.body) {
                observer.observe(document.body, { childList: true, subtree: true });
            }
        });
    }
})();
