const resourceFinderStatus = document.querySelector('#resource-finder-host-status');
const resourceFinderStartButton = document.querySelector('#resource-finder-start');
const resourceFinderResetButton = document.querySelector('#resource-finder-reset');
const resourceFinderToggles = Array.from(
    document.querySelectorAll('[data-resource-toggle]')
);

function renderResourceState(state) {
    state.resources.forEach((resource) => {
        const count = document.querySelector('#resource-count-' + resource.id);
        if (count) count.textContent = resource.count + '명';
        const names = document.querySelector('#resource-selected-' + resource.id);
        names.replaceChildren();
        resource.names.forEach((name) => {
            const item = document.createElement('li');
            item.textContent = name;
            names.appendChild(item);
        });
        if (!state.started) {
            names.hidden = true;
            document.querySelector(
                '[data-resource-toggle="' + resource.id + '"]'
            ).setAttribute('aria-expanded', 'false');
        }
    });
    resourceFinderStartButton.hidden = state.started;
    resourceFinderStartButton.disabled = state.started;
    resourceFinderResetButton.hidden = !state.started;
    resourceFinderResetButton.disabled = false;
    resourceFinderStatus.textContent = state.started
        ? '참가자가 자원을 선택하고 있습니다.'
        : '진행을 시작하면 참가자가 자원을 선택할 수 있습니다.';
}

resourceFinderToggles.forEach((button) => {
    button.addEventListener('click', () => {
        const names = document.querySelector(
            '#resource-selected-' + button.dataset.resourceToggle
        );
        names.hidden = !names.hidden;
        button.setAttribute('aria-expanded', String(!names.hidden));
    });
});

function showResourceError(response, fallback) {
    resourceFinderStatus.textContent = (response && response.message) || fallback;
}

socket.on('resource_state', renderResourceState);
socket.on('connect', () => {
    socket.emit('resource_host_sync', (response) => {
        if (response && response.ok) renderResourceState(response);
        else showResourceError(response, '자원 선택 상태를 불러오지 못했습니다.');
    });
});

resourceFinderStartButton.addEventListener('click', () => {
    resourceFinderStartButton.disabled = true;
    socket.emit('resource_start', (response) => {
        if (!response || !response.ok) {
            showResourceError(response, '진행을 시작하지 못했습니다.');
            resourceFinderStartButton.disabled = false;
            return;
        }
        renderResourceState(response);
    });
});

resourceFinderResetButton.addEventListener('click', () => {
    resourceFinderResetButton.disabled = true;
    socket.emit('resource_reset', (response) => {
        if (!response || !response.ok) {
            showResourceError(response, '선택을 초기화하지 못했습니다.');
            resourceFinderResetButton.disabled = false;
            return;
        }
        renderResourceState(response);
    });
});
