(() => {
    'use strict';

    if (window.__lbwusCampanitaRtInit) return;
    window.__lbwusCampanitaRtInit = true;

    function leerCookie(nombre) {
        const prefijo = nombre + '=';
        const partes = document.cookie ? document.cookie.split(';') : [];
        for (let i = 0; i < partes.length; i += 1) {
            const c = partes[i].trim();
            if (c.startsWith(prefijo)) {
                return decodeURIComponent(c.slice(prefijo.length));
            }
        }
        return '';
    }

    function actualizarCampanitasUsuario(sinLeer) {
        document.querySelectorAll('.notif-btn[data-notif-url]').forEach((btn) => {
            let badge = btn.querySelector('.notif-contador');
            if (sinLeer > 0) {
                if (!badge) {
                    badge = document.createElement('span');
                    badge.className = 'notif-contador';
                    badge.setAttribute('aria-hidden', 'true');
                    btn.appendChild(badge);
                }
                badge.textContent = String(sinLeer);
                badge.hidden = false;
                btn.setAttribute('aria-label', 'Notificaciones: ' + sinLeer + ' sin leer');
            } else {
                if (badge) {
                    badge.remove();
                }
                btn.setAttribute('aria-label', 'Notificaciones');
            }
        });
    }

    function renderizarCajonAdmin(ultimas) {
        const cont = document.getElementById('drawer-notificaciones-dinamicas');
        if (!cont) return;
        cont.innerHTML = '';
        if (!Array.isArray(ultimas) || ultimas.length === 0) return;

        ultimas.forEach((n) => {
            const item = document.createElement('div');
            item.className = 'notification-item' + (n.leida ? '' : ' unread');

            const iconWrap = document.createElement('div');
            iconWrap.className = 'notification-icon ' + (n.leida ? 'blue' : 'amber');
            const icon = document.createElement('i');
            icon.className = 'bi bi-bell-fill';
            icon.setAttribute('aria-hidden', 'true');
            iconWrap.appendChild(icon);

            const content = document.createElement('div');
            content.className = 'notification-content';

            const title = document.createElement('p');
            title.className = 'notification-title';
            if (n.enlace) {
                const a = document.createElement('a');
                a.href = n.enlace;
                a.textContent = n.texto;
                title.appendChild(a);
            } else {
                title.textContent = n.texto;
            }

            const desc = document.createElement('p');
            desc.className = 'notification-desc';
            desc.textContent = n.creada || '';

            content.append(title, desc);
            item.append(iconWrap, content);
            cont.appendChild(item);
        });
    }

    function actualizarCampanaAdmin(sinLeer, ultimas) {
        const btn = document.querySelector('[data-notif-campana]');
        if (!btn) return;
        const tieneAvisos = btn.dataset.tieneAvisos === '1';
        let dot = document.getElementById('notif-badge-dot');
        const mostrar = tieneAvisos || sinLeer > 0;
        if (mostrar) {
            if (!dot) {
                dot = document.createElement('span');
                dot.className = 'notification-badge-dot';
                dot.id = 'notif-badge-dot';
                btn.appendChild(dot);
            }
            dot.hidden = false;
        } else if (dot) {
            dot.hidden = true;
        }
        renderizarCajonAdmin(ultimas);
    }

    function arrancar() {
        const fuente = document.querySelector('[data-notif-url]');
        if (!fuente) return;
        const url = fuente.dataset.notifUrl;
        if (!url) return;

        let consultando = false;
        let ultimoSinLeer = null;

        function revisar() {
            if (document.hidden || consultando) return;
            consultando = true;
            fetch(url, {
                headers: { 'X-Requested-With': 'XMLHttpRequest' },
                credentials: 'same-origin',
                cache: 'no-store',
            })
                .then((res) => (res.ok ? res.json() : null))
                .then((data) => {
                    if (!data || typeof data.sin_leer !== 'number') return;
                    ultimoSinLeer = data.sin_leer;
                    actualizarCampanitasUsuario(data.sin_leer);
                    actualizarCampanaAdmin(data.sin_leer, data.ultimas || []);
                })
                .catch(() => {})
                .finally(() => {
                    consultando = false;
                });
        }

        const btnAdmin = document.querySelector('[data-notif-campana]');
        if (btnAdmin && btnAdmin.dataset.notifLeerUrl) {
            btnAdmin.addEventListener('click', () => {
                const drawer = document.getElementById('notifications-drawer');
                if (!drawer || !drawer.classList.contains('active')) return;
                if (ultimoSinLeer === 0) return;
                fetch(btnAdmin.dataset.notifLeerUrl, {
                    method: 'POST',
                    headers: {
                        'X-Requested-With': 'XMLHttpRequest',
                        'X-CSRFToken': leerCookie('csrftoken'),
                    },
                    credentials: 'same-origin',
                })
                    .then((res) => (res.ok ? res.json() : null))
                    .then((data) => {
                        if (data && data.success) {
                            ultimoSinLeer = 0;
                            actualizarCampanaAdmin(0, null);
                        }
                    })
                    .catch(() => {});
            });
        }

        revisar();
        setInterval(revisar, 3000);
        document.addEventListener('visibilitychange', () => {
            if (!document.hidden) revisar();
        });
        window.addEventListener('focus', revisar);
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', arrancar);
    } else {
        arrancar();
    }
})();
