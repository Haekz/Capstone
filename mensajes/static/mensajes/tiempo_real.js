(function () {
    'use strict';

    function construirElemento(modo, m, autorOtro) {
        if (modo === 'profesor') {
            const fila = document.createElement('div');
            fila.className = 'profe-chat-bubble-row ' + (m.propio ? 'sent' : 'received');
            fila.dataset.msgId = String(m.id);

            const burbuja = document.createElement('div');
            burbuja.className = 'profe-chat-bubble';

            const p = document.createElement('p');
            p.textContent = m.texto;

            const hora = document.createElement('span');
            hora.className = 'profe-chat-msg-time';
            hora.textContent = m.hora;

            burbuja.appendChild(p);
            burbuja.appendChild(hora);
            fila.appendChild(burbuja);
            return fila;
        }

        if (modo === 'alumno') {
            const fila = document.createElement('div');
            fila.className = 'message-row ' + (m.propio ? 'sent' : 'received');
            fila.dataset.msgId = String(m.id);

            const burbuja = document.createElement('div');
            burbuja.className = 'message-bubble';

            const p = document.createElement('p');
            p.textContent = m.texto;

            const hora = document.createElement('span');
            hora.className = 'msg-time';
            hora.textContent = m.hora;

            burbuja.appendChild(p);
            burbuja.appendChild(hora);
            fila.appendChild(burbuja);
            return fila;
        }

        const item = document.createElement('li');
        item.dataset.msgId = String(m.id);
        item.style.cssText = 'padding:12px 14px; border:1px solid var(--border, #c8c8c8); border-radius:10px;';

        const autor = document.createElement('strong');
        autor.textContent = m.propio ? 'Tú' : (autorOtro || 'Profesor');

        const hora = document.createElement('small');
        hora.textContent = ' · ' + m.hora;

        const p = document.createElement('p');
        p.style.margin = '6px 0 0';
        p.textContent = m.texto;

        item.appendChild(autor);
        item.appendChild(hora);
        item.appendChild(p);
        return item;
    }

    function actualizarResumenLista(modo, m) {
        const activo = document.querySelector('a[aria-current="true"]');
        if (!activo) return;
        const preview = m.texto.length > 60 ? m.texto.slice(0, 59) + '…' : m.texto;

        if (modo === 'profesor') {
            const msgEl = activo.querySelector('.profe-chat-last-msg');
            const timeEl = activo.querySelector('.profe-chat-time');
            if (msgEl) msgEl.textContent = preview;
            if (timeEl) timeEl.textContent = m.hora;
        } else if (modo === 'alumno') {
            const msgEl = activo.querySelector('.contact-last-msg');
            const timeEl = activo.querySelector('.contact-time');
            if (msgEl) msgEl.textContent = preview;
            if (timeEl) timeEl.textContent = m.hora;
        } else if (activo.parentElement) {
            const smallEl = activo.parentElement.querySelector('small');
            if (smallEl) smallEl.textContent = m.hora + ' · ' + preview;
        }
    }

    function inicializar(contenedor) {
        const urlNuevos = contenedor.dataset.urlNuevos;
        const modo = contenedor.dataset.modo;
        const autorOtro = contenedor.dataset.autorOtro || '';
        const log = contenedor.querySelector('[role="log"]');
        if (!urlNuevos || !modo || !log) return;

        let ultimoId = 0;
        log.querySelectorAll('[data-msg-id]').forEach((el) => {
            const id = parseInt(el.dataset.msgId, 10);
            if (id > ultimoId) ultimoId = id;
        });

        function bajarScroll() {
            log.scrollTop = log.scrollHeight;
        }

        function cercaDelFinal() {
            return log.scrollHeight - log.scrollTop - log.clientHeight < 90;
        }

        function quitarVacio() {
            if (log.querySelector('[data-msg-id]')) return;
            Array.from(log.children).forEach((hijo) => {
                if (!hijo.dataset.msgId) hijo.remove();
            });
        }

        function agregarMensaje(m, forzarScroll) {
            if (log.querySelector('[data-msg-id="' + m.id + '"]')) return false;
            const estabaAbajo = forzarScroll || cercaDelFinal();
            quitarVacio();
            log.appendChild(construirElemento(modo, m, autorOtro));
            if (m.id > ultimoId) ultimoId = m.id;
            actualizarResumenLista(modo, m);
            if (estabaAbajo) bajarScroll();
            return true;
        }

        bajarScroll();

        const form = contenedor.querySelector('form[method="post"]');
        let avisoError = null;

        function mostrarError(texto) {
            if (!form) return;
            if (!avisoError) {
                avisoError = document.createElement('p');
                avisoError.setAttribute('role', 'alert');
                avisoError.style.cssText = 'margin:0; padding:10px 16px; background:#fdecea; color:#8a1c1c; font-weight:600;';
                form.parentNode.insertBefore(avisoError, form);
            }
            avisoError.textContent = texto || 'No pudimos enviar el mensaje.';
        }

        function limpiarError() {
            if (avisoError) {
                avisoError.remove();
                avisoError = null;
            }
        }

        if (form) {
            form.addEventListener('submit', function (event) {
                event.preventDefault();
                if (form.dataset.enviando === '1') return;

                const input = form.querySelector('input[name="texto"]');
                const boton = form.querySelector('button[type="submit"]');
                if (!input || !input.value.trim()) return;

                form.dataset.enviando = '1';
                if (boton) boton.disabled = true;
                limpiarError();

                // El campo se vacia al salir y no al llegar la respuesta: si no, se borraba lo que se escribia
                // mientras tanto (se tecleaba "aa" y se guardaba "a").
                const datos = new FormData(form);
                const enviado = input.value;
                input.value = '';
                const devolverTexto = () => {
                    input.value = input.value ? enviado + ' ' + input.value : enviado;
                };

                fetch(form.action, {
                    method: 'POST',
                    headers: { 'X-Requested-With': 'XMLHttpRequest' },
                    body: datos,
                    credentials: 'same-origin',
                })
                    .then((res) => res.json().then((data) => ({ ok: res.ok, data })).catch(() => ({ ok: false, data: {} })))
                    .then(({ ok, data }) => {
                        if (ok && data.success && data.mensaje) {
                            agregarMensaje(data.mensaje, true);
                        } else {
                            devolverTexto();
                            mostrarError(data.error || 'No se pudo enviar el mensaje.');
                        }
                    })
                    .catch(() => {
                        devolverTexto();
                        mostrarError('Error de conexión al enviar el mensaje.');
                    })
                    .finally(() => {
                        delete form.dataset.enviando;
                        if (boton) boton.disabled = false;
                        input.focus();
                    });
            });
        }

        let consultando = false;
        function revisarNuevos() {
            if (document.hidden || consultando) return;
            consultando = true;
            fetch(urlNuevos + '?despues=' + encodeURIComponent(ultimoId), {
                headers: { 'X-Requested-With': 'XMLHttpRequest' },
                credentials: 'same-origin',
            })
                .then((res) => (res.ok ? res.json() : null))
                .then((data) => {
                    if (!data || !Array.isArray(data.mensajes)) return;
                    data.mensajes.forEach((m) => agregarMensaje(m, false));
                })
                .catch(() => {})
                .finally(() => {
                    consultando = false;
                });
        }

        setInterval(revisarNuevos, 2500);
        document.addEventListener('visibilitychange', () => {
            if (!document.hidden) revisarNuevos();
        });
    }

    function arrancar() {
        document.querySelectorAll('[data-chat-rt]').forEach(inicializar);
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', arrancar);
    } else {
        arrancar();
    }
})();
