const joinInfo = document.querySelector('#join-info');
const joinInfoCard = document.querySelector('#join-info-card');
const joinInfoToggle = document.querySelector('#join-info-toggle');

if (joinInfo && joinInfoCard && joinInfoToggle) {
    function setJoinInfoExpanded(expanded) {
        joinInfo.classList.toggle('is-expanded', expanded);
        document.body.classList.toggle('join-info-open', expanded);
        joinInfoCard.setAttribute('aria-modal', String(expanded));
        joinInfoToggle.setAttribute('aria-expanded', String(expanded));
        joinInfoToggle.setAttribute(
            'aria-label',
            expanded ? '접속 정보 축소' : '접속 코드와 QR 코드 확대'
        );
    }

    joinInfoToggle.addEventListener('click', (event) => {
        event.preventDefault();
        setJoinInfoExpanded(!joinInfo.classList.contains('is-expanded'));
    });

    joinInfo.addEventListener('click', (event) => {
        if (
            event.target === joinInfo
            && joinInfo.classList.contains('is-expanded')
        ) {
            setJoinInfoExpanded(false);
        }
    });

    document.addEventListener('keydown', (event) => {
        if (event.key === 'Escape' && joinInfo.classList.contains('is-expanded')) {
            setJoinInfoExpanded(false);
        }
    });
}
