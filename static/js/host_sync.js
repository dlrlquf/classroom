(() => {
    function currentPath() {
        return window.location.pathname + window.location.search;
    }

    function isHostPath(path) {
        const pathname = path.split('?', 1)[0];
        return pathname === '/'
            || pathname === '/admin-home'
            || /^\/room\/[A-Za-z0-9_-]+$/.test(pathname)
            || /^\/app\/[A-Za-z0-9_-]+$/.test(pathname);
    }

    function navigateHostView(path) {
        if (!isHostPath(path)) return;
        if (!socket.connected) {
            socket.once('connect', () => navigateHostView(path));
            socket.connect();
            return;
        }
        socket.emit('host_view_navigate', { path }, (response) => {
            if (!response || !response.ok) {
                window.alert(
                    (response && response.message) || '호스트 화면을 동기화하지 못했습니다.'
                );
                return;
            }
            if (response.path !== currentPath()) {
                window.location.assign(response.path);
            }
        });
    }

    window.navigateHostView = navigateHostView;
    window.refreshHostViews = function () {
        socket.emit('host_view_refresh', { path: currentPath() }, (response) => {
            if (!response || !response.ok) {
                window.alert(
                    (response && response.message)
                    || '호스트 화면을 새로고침하지 못했습니다.'
                );
            }
        });
    };

    document.addEventListener('click', (event) => {
        if (
            event.defaultPrevented
            || event.button !== 0
            || event.metaKey
            || event.ctrlKey
            || event.shiftKey
            || event.altKey
            || !(event.target instanceof Element)
        ) {
            return;
        }
        const link = event.target.closest('a[href]');
        if (
            !link
            || link.hasAttribute('download')
            || (link.target && link.target !== '_self')
        ) {
            return;
        }
        const url = new URL(link.href, window.location.href);
        const path = url.pathname + url.search;
        if (url.origin !== window.location.origin || !isHostPath(url.pathname)) {
            return;
        }
        if (path === currentPath()) return;
        event.preventDefault();
        navigateHostView(path);
    });

    document.addEventListener('submit', (event) => {
        if (
            event.defaultPrevented
            || !(event.target instanceof HTMLFormElement)
            || event.target.method.toLowerCase() !== 'post'
        ) {
            return;
        }
        event.preventDefault();
        const form = event.target;
        sessionStorage.setItem('refresh-host-views-after-submit', 'true');
        HTMLFormElement.prototype.submit.call(form);
    });

    socket.on('host_view_changed', (data) => {
        if (
            data
            && isHostPath(data.path)
            && data.path !== currentPath()
        ) {
            window.location.assign(data.path);
        }
    });

    socket.on('host_view_refresh', (data) => {
        if (!data || !isHostPath(data.path)) return;
        if (data.path === currentPath()) {
            window.location.reload();
        } else {
            window.location.assign(data.path);
        }
    });

    socket.on('connect', () => {
        socket.emit('host_view_sync', { path: currentPath() }, (response) => {
            if (!response || !response.ok) {
                window.alert(
                    (response && response.message) || '호스트 화면을 동기화하지 못했습니다.'
                );
                return;
            }
            if (response.path !== currentPath()) {
                window.location.replace(response.path);
            }
        });
        if (sessionStorage.getItem('refresh-host-views-after-submit') === 'true') {
            sessionStorage.removeItem('refresh-host-views-after-submit');
            window.refreshHostViews();
        }
    });

    window.addEventListener('load', () => {
        if (!socket.connected) socket.connect();
    }, { once: true });
})();
