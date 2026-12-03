const participantList = document.querySelector('#participant-list');
const participantCount = document.querySelector('#participant-count');
const participantAdminSelect = document.querySelector('#admin-participant-select');

function renderParticipants(participants) {
    participantCount.textContent = String(participants.length);
    participantList.replaceChildren();
    const selectedClientId = participantAdminSelect
        && (participantAdminSelect.value
            || participantAdminSelect.dataset.appliedClientId);
    if (participantAdminSelect) {
        participantAdminSelect.replaceChildren();
        const hostOption = document.createElement('option');
        hostOption.value = '';
        hostOption.textContent = '지정 안 함 (호스트만 관리자)';
        participantAdminSelect.appendChild(hostOption);
    }
    participants.forEach((participant) => {
        const item = document.createElement('li');
        const name = document.createElement('span');
        name.className = 'participant-name';
        name.textContent = participant.name;
        const requestButton = document.createElement('button');
        requestButton.type = 'button';
        requestButton.className = 'participant-name-change';
        requestButton.dataset.clientId = participant.client_id;
        requestButton.textContent = '✏️';
        requestButton.title = '이름 변경 요청';
        requestButton.setAttribute('aria-label', '이름 변경 요청');
        const removeButton = document.createElement('button');
        removeButton.type = 'button';
        removeButton.className = 'participant-remove';
        removeButton.dataset.clientId = participant.client_id;
        removeButton.textContent = '🗑️';
        removeButton.title = '참가자 내보내기';
        removeButton.setAttribute('aria-label', '참가자 내보내기');
        item.append(name, requestButton, removeButton);
        participantList.appendChild(item);
        if (participantAdminSelect) {
            const option = document.createElement('option');
            option.value = participant.client_id;
            option.textContent = participant.name;
            participantAdminSelect.appendChild(option);
        }
    });
    if (
        participantAdminSelect
        && participants.some((participant) => participant.client_id === selectedClientId)
    ) {
        participantAdminSelect.value = selectedClientId;
    }
}

participantList.addEventListener('click', (event) => {
    const button = event.target.closest(
        '.participant-name-change, .participant-remove'
    );
    if (!button || button.disabled) return;
    const isRemoveButton = button.classList.contains('participant-remove');
    button.disabled = true;
    button.textContent = '…';
    const action = isRemoveButton ? 'participant_kick' : 'participant_name_change_request';
    const pendingLabel = isRemoveButton
        ? '참가자 내보내는 중'
        : '이름 변경 요청 전송 중';
    button.title = pendingLabel;
    button.setAttribute('aria-label', pendingLabel);
    socket.emit(
        action,
        { client_id: button.dataset.clientId },
        (response) => {
            if (response && response.ok) {
                if (!isRemoveButton) {
                    button.textContent = '✓';
                    button.title = '이름 변경 요청 전송됨';
                    button.setAttribute('aria-label', '이름 변경 요청 전송됨');
                }
                return;
            }
            button.disabled = false;
            const icon = isRemoveButton ? '🗑️' : '✏️';
            const label = isRemoveButton ? '참가자 내보내기' : '이름 변경 요청';
            button.textContent = icon;
            button.title = label;
            button.setAttribute('aria-label', label);
            window.alert(
                (response && response.message) || (
                    isRemoveButton
                        ? '참가자를 내보내지 못했습니다.'
                        : '이름 변경을 요청하지 못했습니다.'
                )
            );
        }
    );
});

socket.on('host_participants', (data) => renderParticipants(data.participants));
socket.on('connect', () => {
    socket.emit('participants_sync', (response) => {
        if (response && response.ok) renderParticipants(response.participants);
    });
});
