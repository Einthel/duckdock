/**
 * DuckDock Universal HTML5 / MediaSession Media Bridge
 * Работает на YouTube, YouTube Music, Twitch и любых сторонних веб-сервисах.
 */
(function () {
    'use strict';

    if (window.__duckdock_media_bridge_initialized) return;
    window.__duckdock_media_bridge_initialized = true;

    function getHost() {
        return ((window.location && window.location.hostname) || '').toLowerCase();
    }

    function pickMediaElement() {
        const elements = Array.from(document.querySelectorAll('video, audio'));
        if (!elements.length) return null;
        const playing = elements.find(el => !el.paused && !el.ended && el.readyState > 0);
        if (playing) return playing;
        const withSrc = elements.find(el => el.currentSrc || el.src || el.readyState > 0);
        return withSrc || elements[0];
    }

    function readMediaSessionMetadata() {
        const ms = navigator.mediaSession;
        const meta = ms && ms.metadata ? ms.metadata : null;
        if (!meta) return { title: '', artist: '', album: '' };
        return {
            title: (meta.title || '').trim(),
            artist: (meta.artist || '').trim(),
            album: (meta.album || '').trim()
        };
    }

    window.__duckdock_get_media_state = function () {
        const host = getHost();
        const isYtm = host === 'music.youtube.com' || host.endsWith('.music.youtube.com');
        const isYouTube = host.includes('youtube.com');
        const mediaEl = pickMediaElement();
        const msMeta = readMediaSessionMetadata();

        let title = '';
        let artist = '';
        let album = msMeta.album || '';

        if (isYtm) {
            const titleEl = document.querySelector('ytmusic-player-bar .title') ||
                            document.querySelector('.title.ytmusic-player-bar') ||
                            document.querySelector('ytmusic-player-queue-item[selected] .song-title');
            const bylineEl = document.querySelector('ytmusic-player-bar .byline') ||
                             document.querySelector('.byline.ytmusic-player-bar') ||
                             document.querySelector('ytmusic-player-queue-item[selected] .byline');
            title = titleEl ? (titleEl.textContent || titleEl.innerText || '').trim() : '';
            artist = bylineEl ? (bylineEl.textContent || bylineEl.innerText || '').trim() : '';
        }

        if (!title) title = msMeta.title;
        if (!artist) artist = msMeta.artist;

        if (!title && isYouTube) {
            const ytTitle = document.querySelector('h1.ytd-watch-metadata yt-formatted-string, #title h1 yt-formatted-string');
            if (ytTitle) {
                title = (ytTitle.textContent || ytTitle.innerText || '').trim();
            }
        }

        if (!title && mediaEl && !mediaEl.paused) {
            title = (document.title || '').replace(/\s*[-–|]\s*(YouTube|Twitch).*$/i, '').trim();
        }

        let isPlaying = false;
        if (mediaEl) {
            isPlaying = !mediaEl.paused && !mediaEl.ended && mediaEl.readyState > 0;
        } else if (navigator.mediaSession && navigator.mediaSession.playbackState === 'playing') {
            isPlaying = true;
        } else if (isYtm) {
            const playPauseBtn = document.querySelector('#play-pause-button');
            if (playPauseBtn) {
                const label = (playPauseBtn.getAttribute('aria-label') || '').toLowerCase();
                isPlaying = label.includes('pause') || label.includes('пауза');
            }
        }

        let positionMs = 0;
        let durationMs = 0;
        if (mediaEl && Number.isFinite(mediaEl.currentTime)) {
            positionMs = Math.max(0, Math.floor(mediaEl.currentTime * 1000));
        }
        if (mediaEl && Number.isFinite(mediaEl.duration) && mediaEl.duration > 0) {
            durationMs = Math.max(0, Math.floor(mediaEl.duration * 1000));
        }

        return {
            title: title || (isPlaying ? (document.title || 'Media') : ''),
            artist: artist || '',
            album: album || '',
            is_playing: isPlaying,
            position_ms: positionMs,
            duration_ms: durationMs
        };
    };

    window.__duckdock_media_action = function (action) {
        const host = getHost();
        const isYtm = host === 'music.youtube.com' || host.endsWith('.music.youtube.com');
        const isYouTube = host.includes('youtube.com');
        const mediaEl = pickMediaElement();

        if (action === 'toggle_play' || action === 'play_pause') {
            if (isYtm) {
                const btn = document.querySelector('#play-pause-button');
                if (btn) {
                    const target = btn.querySelector('button') || btn;
                    if (typeof target.click === 'function') {
                        target.click();
                        return true;
                    }
                }
            }
            if (isYouTube && !isYtm) {
                const ytBtn = document.querySelector('.ytp-play-button');
                if (ytBtn && typeof ytBtn.click === 'function') {
                    ytBtn.click();
                    return true;
                }
            }
            if (mediaEl) {
                if (mediaEl.paused) {
                    const p = mediaEl.play();
                    if (p && typeof p.catch === 'function') p.catch(() => {});
                } else {
                    mediaEl.pause();
                }
                return true;
            }
        } else if (action === 'next') {
            if (isYtm) {
                const btn = document.querySelector(
                    '.next-button.ytmusic-player-bar, ytmusic-player-bar .next-button, #next-button'
                );
                if (btn) {
                    const target = btn.querySelector('button') || btn;
                    if (typeof target.click === 'function') {
                        target.click();
                        return true;
                    }
                }
            }
            if (isYouTube) {
                const ytNext = document.querySelector('.ytp-next-button');
                if (ytNext && typeof ytNext.click === 'function') {
                    ytNext.click();
                    return true;
                }
            }
        } else if (action === 'prev' || action === 'previous') {
            if (isYtm) {
                const btn = document.querySelector(
                    '.previous-button.ytmusic-player-bar, ytmusic-player-bar .previous-button, #previous-button'
                );
                if (btn) {
                    const target = btn.querySelector('button') || btn;
                    if (typeof target.click === 'function') {
                        target.click();
                        return true;
                    }
                }
            }
            if (isYouTube) {
                const ytPrev = document.querySelector('.ytp-prev-button');
                if (ytPrev && typeof ytPrev.click === 'function') {
                    ytPrev.click();
                    return true;
                }
            }
        }
        return false;
    };
})();
