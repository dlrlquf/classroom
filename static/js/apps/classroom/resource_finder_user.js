registerUserApp('resource_finder', (root) => {
    const scope = createSocketScope();
    const status = root.querySelector('#resource-finder-user-status');
    const options = root.querySelector('#resource-finder-options');
    const buttons = Array.from(root.querySelectorAll('[data-resource-choice]'));
    let started = false;
    let selectedChoice = null;

    function renderChoice() {
        buttons.forEach((button) => {
            const selected = button.dataset.resourceChoice === selectedChoice;
            button.classList.toggle('selected', selected);
            button.setAttribute('aria-pressed', String(selected));
        });
        if (selectedChoice) {
            const selectedButton = buttons.find(
                (button) => button.dataset.resourceChoice === selectedChoice
            );
            status.textContent = selectedButton
                ? '선택한 자원: ' + selectedButton.textContent.trim()
                    + '. 다시 선택할 수 있습니다.'
                : '자원을 선택했습니다. 다시 선택할 수 있습니다.';
        } else {
            status.textContent = '자원 하나를 선택하세요.';
        }
    }

    function renderAvailability(isStarted) {
        started = isStarted;
        options.hidden = !started;
        if (!started) {
            selectedChoice = null;
            buttons.forEach((button) => {
                button.classList.remove('selected');
                button.setAttribute('aria-pressed', 'false');
            });
            status.textContent = '호스트가 진행을 시작하면 선택할 수 있습니다.';
        } else {
            renderChoice();
        }
    }

    function sync() {
        socket.emit('resource_user_sync', (response) => {
            if (!response || !response.ok) {
                status.textContent = (response && response.message)
                    || '자원 찾기 상태를 불러오지 못했습니다.';
                return;
            }
            selectedChoice = response.choice;
            renderAvailability(response.started);
        });
    }

    buttons.forEach((button) => {
        button.addEventListener('click', () => {
            if (!started) return;
            socket.emit(
                'resource_choose',
                { choice: button.dataset.resourceChoice },
                (response) => {
                    if (!response || !response.ok) {
                        status.textContent = (response && response.message)
                            || '자원을 선택하지 못했습니다.';
                        return;
                    }
                    if (!started) return;
                    selectedChoice = response.choice;
                    renderChoice();
                }
            );
        });
    });

    scope.on('resource_available', (data) => renderAvailability(data.started));
    scope.on('connect', sync);
    sync();
    return () => scope.dispose();
});
