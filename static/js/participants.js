const participantList = document.querySelector('#participant-list');
const participantCount = document.querySelector('#participant-count');
const participantAdminSelect = document.querySelector('#admin-participant-select');

function renderParticipants(participants) {
    participantCount.textContent = String(participants.length);
    participantList.replaceChildren();
    const selectedClientId = participantAdminSelect && participantAdminSelect.value;
    if (participantAdminSelect) {
        participantAdminSelect.replaceChildren();
        const hostOption = document.createElement('option');
        hostOption.value = '';
        hostOption.textContent = '지정 안 함 (호스트만 관리자)';
        participantAdminSelect.appendChild(hostOption);
    }
    participants.forEach((participant) => {
        const item = document.createElement('li');
        item.textContent = participant.name;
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

socket.on('host_participants', (data) => renderParticipants(data.participants));
socket.on('connect', () => {
    socket.emit('participants_sync', (response) => {
        if (response && response.ok) renderParticipants(response.participants);
    });
});
