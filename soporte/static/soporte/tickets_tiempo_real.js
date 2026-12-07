(() => {
    'use strict';

    const $ = (sel, raiz = document) => raiz.querySelector(sel);
    const $$ = (sel, raiz = document) => [...raiz.querySelectorAll(sel)];

    function textoConSaltos(contenedor, texto) {
        const partes = String(texto || '').split(/\r?\n/);
        partes.forEach((linea, idx) => {
            if (idx > 0) contenedor.appendChild(document.createElement('br'));
            contenedor.appendChild(document.createTextNode(linea));
        });
    }

    function construirMensaje(modo, m) {
        const li = document.createElement('li');
        li.dataset.msgId = String(m.id);

        if (modo === 'usuario') {
            li.style.cssText = 'padding:12px 14px; border:1px solid var(--border, #c8c8c8); border-radius:10px;';
        }

        const strong = document.createElement('strong');
        strong.textContent = m.autor;

        const small = document.createElement('small');
        small.textContent = ' · ' + m.hora;

        const p = document.createElement('p');
        if (modo === 'usuario') p.style.margin = '6px 0 0';
        textoConSaltos(p, m.texto);

        li.append(strong, document.createTextNode(' '), small, p);
        return li;
    }

    function mostrarAviso(contenedor, texto, esError) {
        let aviso = $('[data-ticket-aviso]', contenedor);
        if (!aviso) {
            aviso = document.createElement('p');
            aviso.dataset.ticketAviso = '1';
            aviso.setAttribute('role', esError ? 'alert' : 'status');
            contenedor.prepend(aviso);
        }
        aviso.style.cssText = esError
            ? 'margin:0 0 10px; padding:10px 14px; border-radius:8px; background:#fdecea; color:#8a1c1c; font-weight:600;'
            : 'margin:0 0 10px; padding:10px 14px; border-radius:8px; background:#eef7f0; color:#1b5e20; font-weight:600;';
        aviso.textContent = texto;
        if (!esError) {
            clearTimeout(aviso._timer);
            aviso._timer = setTimeout(() => aviso.remove(), 4000);
        }
    }

    function inicializarDetalle(raiz) {
        const urlActualizaciones = raiz.dataset.ticketRt;
        const modo = raiz.dataset.ticketModo || 'usuario';
        const lista = $('[data-ticket-mensajes]', raiz);
        const formWrap = $('[data-ticket-formulario-wrap]', raiz);
        const chipEstado = $('[data-ticket-estado-chip]', raiz);
        const asignadoEl = $('[data-ticket-asignado]', raiz);
        const escalarEl = $('[data-ticket-escalar]', raiz);
        const estadoForm = $('[data-ticket-estado-form]', raiz);
        if (!urlActualizaciones || !lista) return;

        let ultimoId = 0;
        $$('[data-msg-id]', lista).forEach(el => {
            const id = parseInt(el.dataset.msgId, 10);
            if (id > ultimoId) ultimoId = id;
        });

        let estabaAbierto = !!(formWrap && $('form', formWrap));

        function quitarVacio() {
            if ($('[data-msg-id]', lista)) return;
            Array.from(lista.children).forEach(hijo => {
                if (!hijo.dataset.msgId) hijo.remove();
            });
        }

        function agregarMensaje(m) {
            if (!m || !m.id) return false;
            if ($(`[data-msg-id="${m.id}"]`, lista)) return false;
            quitarVacio();
            lista.appendChild(construirMensaje(modo, m));
            if (m.id > ultimoId) ultimoId = m.id;
            return true;
        }

        function aplicarEstado(data) {
            if (!data) return;
            if (chipEstado && data.estado_display) {
                chipEstado.textContent = data.estado_display;
            }
            if (asignadoEl && 'asignado' in data) {
                asignadoEl.textContent = data.asignado || 'Sin asignar';
            }
            if (estadoForm && data.estado_gestion) {
                $$('button[name="estado_gestion"]', estadoForm).forEach(btn => {
                    btn.classList.toggle('sop-btn--primario', btn.value === data.estado_gestion);
                });
            }
            if (escalarEl && typeof data.abierto === 'boolean') {
                escalarEl.hidden = !data.abierto;
            }
            if (formWrap && typeof data.abierto === 'boolean') {
                const tieneForm = !!$('form', formWrap);
                if (!data.abierto && tieneForm) {
                    const cerrado = document.createElement('p');
                    if (modo === 'soporte') {
                        cerrado.className = 'sop-aviso sop-aviso--pie';
                        cerrado.innerHTML = '<i class="bi bi-check-circle-fill" aria-hidden="true"></i> <span>Este ticket está cerrado.</span>';
                    } else {
                        cerrado.className = 'perfil-prof__vacio';
                        cerrado.textContent = 'Este ticket está cerrado. Si tienes otro problema, abre un ticket nuevo.';
                    }
                    formWrap.innerHTML = '';
                    formWrap.appendChild(cerrado);
                    estabaAbierto = false;
                } else if (data.abierto && !estabaAbierto && (modo !== 'soporte' || data.propio)) {
                    // Si un ticket cerrado fue reabierto por soporte, recargamos para mostrar el formulario completo.
                    window.location.reload();
                }
            }
        }

        const form = formWrap ? $('form', formWrap) : null;
        if (form) {
            const btn = $('button[type="submit"]', form);
            if (btn && !btn.dataset.textoOriginal) {
                btn.dataset.textoOriginal = btn.innerHTML;
            }
            form.addEventListener('submit', ev => {
                if (ev.defaultPrevented) return;
                ev.preventDefault();
                if (form.dataset.enviandoRt === '1') return;
                form.dataset.enviandoRt = '1';

                const body = new FormData(form);
                fetch(form.action || window.location.href, {
                    method: 'POST',
                    headers: { 'X-Requested-With': 'XMLHttpRequest' },
                    body,
                    credentials: 'same-origin',
                })
                    .then(res => res.json().then(data => ({ ok: res.ok, data })).catch(() => ({ ok: false, data: {} })))
                    .then(({ ok, data }) => {
                        if (ok && data.success) {
                            const textarea = $('textarea[name="texto"]', form);
                            if (textarea) {
                                textarea.value = '';
                                textarea.style.height = 'auto';
                                textarea.dispatchEvent(new Event('input', { bubbles: true }));
                            }
                            $$('input[type="checkbox"]', form).forEach(cb => { cb.checked = false; cb.dispatchEvent(new Event('change', { bubbles: true })); });
                            if (data.mensaje) agregarMensaje(data.mensaje);
                            aplicarEstado(data);
                            mostrarAviso(formWrap, data.abierto === false ? 'Ticket cerrado.' : 'Respuesta enviada.', false);
                        } else {
                            mostrarAviso(formWrap, data.error || 'No se pudo enviar la respuesta.', true);
                        }
                    })
                    .catch(() => {
                        mostrarAviso(formWrap, 'Error de conexión al enviar la respuesta.', true);
                    })
                    .finally(() => {
                        delete form.dataset.enviandoRt;
                        const actualBtn = $('button[type="submit"]', form);
                        if (actualBtn) {
                            actualBtn.disabled = false;
                            if (actualBtn.dataset.textoOriginal) {
                                actualBtn.innerHTML = actualBtn.dataset.textoOriginal;
                            }
                        }
                    });
            });
        }

        if (estadoForm) {
            let ultimoBoton = null;
            $$('button[name="estado_gestion"]', estadoForm).forEach(b => {
                b.addEventListener('click', () => { ultimoBoton = b; });
            });
            estadoForm.addEventListener('submit', ev => {
                ev.preventDefault();
                if (estadoForm.dataset.enviandoRt === '1') return;
                const submitter = ev.submitter || ultimoBoton;
                if (!submitter || !submitter.value) return;

                estadoForm.dataset.enviandoRt = '1';
                const body = new FormData(estadoForm);
                body.set('estado_gestion', submitter.value);

                fetch(estadoForm.action, {
                    method: 'POST',
                    headers: { 'X-Requested-With': 'XMLHttpRequest' },
                    body,
                    credentials: 'same-origin',
                })
                    .then(res => res.json().then(data => ({ ok: res.ok, data })).catch(() => ({ ok: false, data: {} })))
                    .then(({ ok, data }) => {
                        if (ok && data.success) {
                            aplicarEstado(data);
                        } else if (formWrap) {
                            mostrarAviso(formWrap, data.error || 'No se pudo cambiar el estado.', true);
                        }
                    })
                    .catch(() => {
                        if (formWrap) mostrarAviso(formWrap, 'Error de conexión al cambiar el estado.', true);
                    })
                    .finally(() => {
                        delete estadoForm.dataset.enviandoRt;
                    });
            });
        }

        let consultando = false;
        function revisarActualizaciones() {
            if (document.hidden || consultando) return;
            consultando = true;
            fetch(urlActualizaciones + '?despues=' + encodeURIComponent(ultimoId), {
                headers: { 'X-Requested-With': 'XMLHttpRequest' },
                credentials: 'same-origin',
                cache: 'no-store',
            })
                .then(res => (res.ok ? res.json() : null))
                .then(data => {
                    if (!data) return;
                    if (Array.isArray(data.mensajes)) {
                        data.mensajes.forEach(agregarMensaje);
                    }
                    aplicarEstado(data);
                })
                .catch(() => {})
                .finally(() => { consultando = false; });
        }

        setInterval(revisarActualizaciones, 2000);
        document.addEventListener('visibilitychange', () => {
            if (!document.hidden) revisarActualizaciones();
        });
        window.addEventListener('focus', revisarActualizaciones);
    }

    function inicializarMisTickets(raiz) {
        const url = raiz.dataset.misTicketsRt;
        const contenido = $('[data-mis-tickets-contenido]', raiz);
        const cuenta = $('[data-mis-tickets-cuenta]', raiz);
        if (!url || !contenido) return;

        let version = '';
        let consultando = false;

        function revisar() {
            if (document.hidden || consultando) return;
            consultando = true;
            const qs = version ? '?v=' + encodeURIComponent(version) : '';
            fetch(url + qs, {
                headers: { 'X-Requested-With': 'XMLHttpRequest' },
                credentials: 'same-origin',
                cache: 'no-store',
            })
                .then(res => (res.ok ? res.json() : null))
                .then(data => {
                    if (!data) return;
                    if (data.v) version = data.v;
                    if (!data.cambio) return;
                    contenido.innerHTML = data.html || '';
                    if (cuenta) {
                        const n = Number(data.count || 0);
                        cuenta.textContent = n + ' ticket' + (n === 1 ? '' : 's');
                        cuenta.hidden = n === 0;
                    }
                })
                .catch(() => {})
                .finally(() => { consultando = false; });
        }

        setInterval(revisar, 3000);
        document.addEventListener('visibilitychange', () => {
            if (!document.hidden) revisar();
        });
        window.addEventListener('focus', revisar);
    }

    function inicializarPanelSoporte(raiz) {
        const url = raiz.dataset.panelRt;
        if (!url) return;

        const tbodyMias = $('[data-panel-tabla="mias"]', raiz);
        const cuentaMias = $('[data-panel-cuenta="mias"]', raiz);
        const tbodyAbiertos = $('[data-panel-tabla="abiertos"]', raiz);
        const cuentaAbiertos = $('[data-panel-cuenta="abiertos"]', raiz);
        const equipoEl = $('[data-panel-equipo]', raiz);
        const asignacionesEl = $('[data-panel-asignaciones]', raiz);

        let version = '';
        let consultando = false;

        function revisar(forzar = false) {
            if ((!forzar && document.hidden) || consultando) return;
            if (!forzar && document.activeElement && document.activeElement.closest('form.sop-reasignar select')) return;
            consultando = true;
            const qs = !forzar && version ? '?v=' + encodeURIComponent(version) : '';
            fetch(url + qs, {
                headers: { 'X-Requested-With': 'XMLHttpRequest' },
                credentials: 'same-origin',
                cache: 'no-store',
            })
                .then(res => (res.ok ? res.json() : null))
                .then(data => {
                    if (!data) return;
                    if (data.v) version = data.v;
                    if (!data.cambio) return;
                    if (tbodyMias && 'mis_tickets_html' in data) {
                        tbodyMias.innerHTML = data.mis_tickets_html;
                    }
                    if (cuentaMias && 'mis_tickets_count' in data) {
                        cuentaMias.textContent = String(data.mis_tickets_count);
                    }
                    if (tbodyAbiertos && 'abiertos_html' in data) {
                        tbodyAbiertos.innerHTML = data.abiertos_html;
                    }
                    if (cuentaAbiertos && 'abiertos_count' in data) {
                        cuentaAbiertos.textContent = String(data.abiertos_count);
                    }
                    if (equipoEl && 'equipo_html' in data) {
                        equipoEl.innerHTML = data.equipo_html;
                    }
                    if (asignacionesEl && 'asignaciones_html' in data) {
                        asignacionesEl.innerHTML = data.asignaciones_html;
                    }
                    if (typeof window.soporteReenlazarPanel === 'function') {
                        window.soporteReenlazarPanel(raiz);
                    }
                })
                .catch(() => {})
                .finally(() => { consultando = false; });
        }

        // Reasignar sin recargar toda la pagina
        raiz.addEventListener('submit', ev => {
            const form = ev.target.closest('form.sop-reasignar');
            if (!form || ev.defaultPrevented) return;
            ev.preventDefault();
            if (form.dataset.enviandoRt === '1') return;
            form.dataset.enviandoRt = '1';

            const btn = $('button[type="submit"]', form);
            fetch(form.action, {
                method: 'POST',
                headers: { 'X-Requested-With': 'XMLHttpRequest' },
                body: new FormData(form),
                credentials: 'same-origin',
            })
                .then(res => res.json().then(data => ({ ok: res.ok, data })).catch(() => ({ ok: false, data: {} })))
                .then(({ ok, data }) => {
                    if (ok && data.success) {
                        revisar(true);
                    } else if (btn) {
                        btn.disabled = false;
                        if (btn.dataset.textoOriginal) btn.innerHTML = btn.dataset.textoOriginal;
                        if (data.error) window.alert(data.error);
                    }
                })
                .catch(() => {
                    if (btn) {
                        btn.disabled = false;
                        if (btn.dataset.textoOriginal) btn.innerHTML = btn.dataset.textoOriginal;
                    }
                })
                .finally(() => {
                    delete form.dataset.enviandoRt;
                    delete form.dataset.enviando;
                });
        });

        setInterval(() => revisar(false), 4000);
        document.addEventListener('visibilitychange', () => {
            if (!document.hidden) revisar(false);
        });
    }

    function arrancar() {
        $$('[data-ticket-rt]').forEach(inicializarDetalle);
        $$('[data-mis-tickets-rt]').forEach(inicializarMisTickets);
        $$('[data-panel-rt]').forEach(inicializarPanelSoporte);
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', arrancar);
    } else {
        arrancar();
    }
})();
