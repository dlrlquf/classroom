(function (global) {
    const mapSizes = {
        small: { columns: 20, rows: 14 },
        medium: { columns: 28, rows: 20 },
        large: { columns: 36, rows: 26 },
    };
    const namespace = 'http://www.w3.org/2000/svg';

    function createLandfliipMapRenderer(container, onSelect) {
        let svg = null;
        let tiles = new Map();
        let owners = new Map();

        function key(q, r) {
            return q + ',' + r;
        }

        function applyChange(q, r, teamId, color) {
            const tile = tiles.get(key(q, r));
            if (!tile) return;
            owners.set(key(q, r), teamId);
            tile.polygon.setAttribute('fill', color);
            tile.group.classList.add('owned');
            tile.group.setAttribute('aria-label', `타일 ${q + 1}, ${r + 1}, ${teamId}팀`);
        }

        function create(sizeId) {
            const dimensions = mapSizes[sizeId];
            if (!dimensions) throw new Error('unknown landfliip map size ' + sizeId);
            const { columns, rows } = dimensions;
            const radius = 18;
            const horizontal = Math.sqrt(3) * radius;
            const width = 2 * radius + horizontal * (columns - 1 + (rows - 1) / 2);
            const height = 2 * radius + 1.5 * radius * (rows - 1);
            svg = document.createElementNS(namespace, 'svg');
            svg.setAttribute('viewBox', `0 0 ${width} ${height}`);
            svg.setAttribute('role', 'group');
            tiles = new Map();
            owners = new Map();
            container.replaceChildren(svg);

            for (let r = 0; r < rows; r += 1) {
                for (let q = 0; q < columns; q += 1) {
                    const x = radius + horizontal * (q + r / 2);
                    const y = radius + 1.5 * radius * r;
                    const group = document.createElementNS(namespace, 'g');
                    group.setAttribute('class', 'landfliip-tile');
                    const points = [];
                    for (let index = 0; index < 6; index += 1) {
                        const angle = (Math.PI / 180) * (60 * index - 30);
                        points.push(
                            (x + radius * Math.cos(angle)) + ',' +
                            (y + radius * Math.sin(angle))
                        );
                    }
                    const polygon = document.createElementNS(namespace, 'polygon');
                    polygon.setAttribute('class', 'landfliip-tile-shape');
                    polygon.setAttribute('points', points.join(' '));
                    polygon.setAttribute('fill', '#f3f4f6');
                    group.appendChild(polygon);

                    const title = document.createElementNS(namespace, 'title');
                    title.textContent = `타일 ${q + 1}, ${r + 1}`;
                    group.appendChild(title);
                    if (onSelect) {
                        group.setAttribute('role', 'button');
                        group.setAttribute('tabindex', '0');
                        group.setAttribute('aria-label', title.textContent);
                        group.addEventListener('click', () => onSelect(q, r));
                        group.addEventListener('keydown', (event) => {
                            if (event.key !== 'Enter' && event.key !== ' ') return;
                            event.preventDefault();
                            onSelect(q, r);
                        });
                    }
                    svg.appendChild(group);
                    tiles.set(key(q, r), { group, polygon });
                }
            }
        }

        function clear() {
            tiles = new Map();
            owners = new Map();
            if (svg) svg.remove();
            svg = null;
        }

        function applySnapshot(changes, colors) {
            changes.forEach(([q, r, teamId]) => {
                applyChange(q, r, teamId, colors.get(teamId) || '#6b7280');
            });
        }

        function getCounts() {
            const counts = new Map();
            owners.forEach((teamId) => {
                counts.set(teamId, (counts.get(teamId) || 0) + 1);
            });
            return counts;
        }

        return { applyChange, applySnapshot, clear, create, getCounts };
    }

    global.LANDFLIIP_MAP_SIZES = mapSizes;
    global.createLandfliipMapRenderer = createLandfliipMapRenderer;
})(window);
