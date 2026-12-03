const CLIENT_ID_KEY = 'clientId';
const SESSION_KEY = 'lobbySession';

const lobbyPanel = document.querySelector('#lobby-panel');
const lobbyForm = document.querySelector('#join-form');
const nameInput = document.querySelector('#name-input');
const codeInputs = Array.from(document.querySelectorAll('.code-input'));
const lobbyStatus = document.querySelector('#join-status');
const adminSessionStatus = document.querySelector('#admin-session-status');
const nameChangePanel = document.querySelector('#name-change-panel');
const nameChangeForm = document.querySelector('#name-change-form');
const nameChangeInput = document.querySelector('#name-change-input');
const nameChangeStatus = document.querySelector('#name-change-status');

function fillCodeInputs(value, startIndex = 0) {
    const digits = String(value).replace(/\D/g, '').slice(0, codeInputs.length - startIndex);
    digits.split('').forEach((digit, offset) => {
        codeInputs[startIndex + offset].value = digit;
    });
    const nextInput = codeInputs[Math.min(startIndex + digits.length, codeInputs.length - 1)];
    nextInput.focus();
    nextInput.select();
}

codeInputs.forEach((input, index) => {
    input.addEventListener('input', () => {
        const digits = input.value.replace(/\D/g, '');
        if (digits.length > 1) {
            fillCodeInputs(digits, index);
            return;
        }
        input.value = digits;
        if (digits && index < codeInputs.length - 1) {
            codeInputs[index + 1].focus();
            codeInputs[index + 1].select();
        }
    });

    input.addEventListener('keydown', (event) => {
        if (event.key === 'Backspace' && !input.value && index > 0) {
            codeInputs[index - 1].focus();
            codeInputs[index - 1].select();
        } else if (event.key === 'ArrowLeft' && index > 0) {
            codeInputs[index - 1].focus();
        } else if (event.key === 'ArrowRight' && index < codeInputs.length - 1) {
            codeInputs[index + 1].focus();
        }
    });

    input.addEventListener('paste', (event) => {
        event.preventDefault();
        fillCodeInputs(event.clipboardData.getData('text'), index);
    });
});

// 기기마다 한 번 만들어 두고, 연결이 끊겨도 같은 사용자로 인식하는 데 쓴다.
function getClientId() {
    let id = localStorage.getItem(CLIENT_ID_KEY);
    if (!id) {
        id = crypto.randomUUID ? crypto.randomUUID()
            : Array.from(crypto.getRandomValues(new Uint8Array(16)),
                (b) => b.toString(16).padStart(2, '0')).join('');
        localStorage.setItem(CLIENT_ID_KEY, id);
    }
    return id;
}

function loadSession() {
    try {
        return JSON.parse(localStorage.getItem(SESSION_KEY)) || null;
    } catch (error) {
        return null;
    }
}

function showLobbyError(message) {
    lobbyStatus.textContent = message;
    lobbyStatus.classList.add('error');
}

const appRoot = document.querySelector('#app-root');
const idleTemplate = document.querySelector('#app-idle-template');

const userApps = {};
const fragmentCache = {};
const scriptCache = {};
let unmountCurrent = null;
let renderToken = 0;
let currentApp = null;
let statusPollTimer = null;
let pendingJoin = null;

// 앱 스크립트가 자신의 mount 함수를 등록한다. mount는 정리(unmount) 함수를 반환한다.
function registerUserApp(appId, mount) {
    userApps[appId] = mount;
}

// 앱이 바뀔 때 소켓 리스너가 쌓이지 않도록 한꺼번에 해제하기 위한 도우미.
function createSocketScope() {
    const handlers = [];
    return {
        on(event, handler) {
            socket.on(event, handler);
            handlers.push([event, handler]);
        },
        dispose() {
            handlers.forEach(([event, handler]) => socket.off(event, handler));
            handlers.length = 0;
        }
    };
}

function loadFragment(appId) {
    if (!fragmentCache[appId]) {
        fragmentCache[appId] = fetch('/user/app/' + encodeURIComponent(appId))
            .then((response) => {
                if (!response.ok) throw new Error('fragment ' + response.status);
                return response.text();
            })
            .catch((error) => {
                delete fragmentCache[appId];
                throw error;
            });
    }
    return fragmentCache[appId];
}

function loadScript(appId) {
    const scriptUrl = userAppScriptUrls[appId];
    if (!scriptUrl) {
        return Promise.reject(new Error('script URL not configured for ' + appId));
    }
    if (!scriptCache[appId]) {
        scriptCache[appId] = new Promise((resolve, reject) => {
            const script = document.createElement('script');
            script.src = scriptUrl;
            script.onload = resolve;
            script.onerror = () => {
                delete scriptCache[appId];
                reject(new Error('script ' + appId));
            };
            document.head.appendChild(script);
        });
    }
    return scriptCache[appId];
}

function clearApp() {
    if (unmountCurrent) unmountCurrent();
    unmountCurrent = null;
    appRoot.replaceChildren();
}

function showApp(appId) {
    const token = ++renderToken;
    currentApp = appId;
    clearApp();
    if (!appId) {
        appRoot.appendChild(idleTemplate.content.cloneNode(true));
        return;
    }
    Promise.all([loadFragment(appId), loadScript(appId)])
        .then((results) => {
            if (token !== renderToken) return;
            appRoot.innerHTML = results[0];
            unmountCurrent = userApps[appId](appRoot) || null;
        })
        .catch(() => {
            if (token !== renderToken) return;
            appRoot.textContent =
                '앱 화면을 불러오지 못했습니다. 잠시 후 다시 시도해 주세요.';
        });
}

function enterApp(appId) {
    lobbyPanel.hidden = true;
    showApp(appId);
}

function stopWaitingForClass() {
    if (statusPollTimer === null) return;
    window.clearInterval(statusPollTimer);
    statusPollTimer = null;
}

function pollClassStatus() {
    return fetch('/class-status', { cache: 'no-store' })
        .then((response) => {
            if (!response.ok) throw new Error('class status ' + response.status);
            return response.json();
        })
        .then((status) => {
            if (!status.started) return;
            stopWaitingForClass();
            socket.connect();
        })
        .catch(() => {
            lobbyStatus.textContent = '수업 시작 여부를 확인하지 못했습니다.';
            lobbyStatus.classList.add('error');
        });
}

function startWaitingForClass() {
    stopWaitingForClass();
    lobbyStatus.textContent = '호스트가 수업을 시작하면 자동으로 연결됩니다.';
    lobbyStatus.classList.remove('error');
    statusPollTimer = window.setInterval(pollClassStatus, 1000);
    if (!socket.connected) socket.connect();
    pollClassStatus();
}

function joinLobby(name, code) {
    socket.emit('user_join', { name, code, client_id: getClientId() }, (response) => {
        if (!response || !response.ok) {
            const message = (response && response.message) || '입장에 실패했습니다.';
            // 만료된 세션 정보는 지워서 재접속 시도를 반복하지 않는다.
            localStorage.removeItem(SESSION_KEY);
            renderToken += 1;
            clearApp();
            lobbyPanel.hidden = false;
            showLobbyError(message);
            return;
        }
        localStorage.setItem(SESSION_KEY, JSON.stringify({ name: response.name, code }));
        lobbyStatus.classList.remove('error');
        enterApp(response.app);
    });
}

const savedSession = loadSession();
if (savedSession) {
    nameInput.value = savedSession.name;
    if (codeInputs.every((input) => !input.value)) {
        fillCodeInputs(savedSession.code);
    }
}

lobbyForm.addEventListener('submit', (event) => {
    event.preventDefault();
    lobbyStatus.classList.remove('error');
    if (!socket.connected) {
        pendingJoin = {
            name: nameInput.value.trim(),
            code: codeInputs.map((input) => input.value).join('')
        };
        lobbyStatus.textContent = '서버에 연결하는 중입니다...';
        lobbyStatus.classList.remove('error');
        socket.connect();
        return;
    }
    joinLobby(
        nameInput.value.trim(),
        codeInputs.map((input) => input.value).join('')
    );
});

nameChangeForm.addEventListener('submit', (event) => {
    event.preventDefault();
    socket.emit(
        'participant_change_name',
        { name: nameChangeInput.value.trim() },
        (response) => {
            if (!response || !response.ok) {
                nameChangeStatus.textContent = (response && response.message)
                    || '이름을 변경하지 못했습니다.';
                nameChangeStatus.classList.add('error');
                return;
            }
            const session = loadSession();
            if (session) {
                session.name = response.name;
                localStorage.setItem(SESSION_KEY, JSON.stringify(session));
            }
            nameInput.value = response.name;
            nameChangePanel.hidden = true;
            nameChangeInput.value = '';
            nameChangeStatus.textContent = '';
            nameChangeStatus.classList.remove('error');
            lobbyStatus.textContent = `이름이 ${response.name}(으)로 변경되었습니다.`;
        }
    );
});

socket.on('name_change_requested', (data) => {
    nameChangeInput.value = '';
    nameChangeStatus.textContent = data && data.current_name
        ? `현재 이름: ${data.current_name}`
        : '';
    nameChangeStatus.classList.remove('error');
    nameChangePanel.hidden = false;
    nameChangeInput.focus();
});

socket.on('participant_kicked', () => {
    localStorage.removeItem(SESSION_KEY);
    pendingJoin = null;
    stopWaitingForClass();
    socket.disconnect();
    renderToken += 1;
    clearApp();
    nameChangePanel.hidden = true;
    lobbyPanel.hidden = false;
    lobbyStatus.textContent =
        '호스트가 접속을 종료했습니다. 다시 참가하려면 이름과 접속 코드를 입력하세요.';
    lobbyStatus.classList.remove('error');
});

socket.on('app_changed', (data) => {
    if (!lobbyPanel.hidden) return;
    enterApp(data.app);
});

socket.on('class_started', (data) => {
    if (!lobbyPanel.hidden) return;
    enterApp(data.app);
});

socket.on('admin_granted', (data) => {
    fetch('/admin-session', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ token: data.token })
    })
        .then((response) => {
            if (!response.ok) throw new Error('admin session ' + response.status);
            adminSessionStatus.textContent = '관리자 화면으로 이동합니다.';
            adminSessionStatus.hidden = false;
            window.location.replace(adminHomeUrl);
        })
        .catch(() => {
            adminSessionStatus.textContent =
                '관리자 화면 권한을 설정하지 못했습니다. 다시 접속해 주세요.';
            adminSessionStatus.classList.add('error');
            adminSessionStatus.hidden = false;
        });
});

socket.on('connect', () => {
    stopWaitingForClass();
    const session = loadSession();
    if (session) {
        joinLobby(session.name, session.code);
    } else if (pendingJoin) {
        const { name, code } = pendingJoin;
        pendingJoin = null;
        joinLobby(name, code);
    }
});

socket.on('connect_error', () => {
    lobbyStatus.textContent =
        '서버에 연결하지 못했습니다. 네트워크와 접속 주소를 확인해 주세요.';
    lobbyStatus.classList.add('error');
});

socket.on('class_stopped', () => {
    socket.disconnect();
    renderToken += 1;
    clearApp();
    lobbyPanel.hidden = false;
    startWaitingForClass();
});

if (initialClassStarted) {
    socket.connect();
} else {
    startWaitingForClass();
}

lobbyForm.dataset.jsReady = 'true';
