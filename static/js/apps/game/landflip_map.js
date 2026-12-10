(function (global) {
    const mapSizes = {
        small: { radius: 9 },
        medium: { radius: 13 },
        large: { radius: 17 },
    };
    const namespace = 'http://www.w3.org/2000/svg';

    function createLandflipMapRenderer(container, onSelect) {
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
<<<<<<< HEAD:static/js/apps/game/landflip_map.js
            const dimensions = mapSizes[sizeId];
            if (!dimensions) throw new Error('unknown landflip map size ' + sizeId);
            const { columns, rows } = dimensions;
            const radius = 18;
            const horizontal = Math.sqrt(3) * radius;
            const width = 2 * radius + horizontal * (columns - 1 + (rows - 1) / 2);
            const height = 2 * radius + 1.5 * radius * (rows - 1);
=======
            const mapSize = mapSizes[sizeId];
            if (!mapSize) {
                throw new Error('unknown landfliip map size ' + sizeId);
            }
            const { radius: mapRadius } = mapSize;
            const tileRadius = 18;
            const horizontal = Math.sqrt(3) * tileRadius;
            const width = horizontal * (2 * mapRadius + 1);
            const height = tileRadius * (3 * mapRadius + 2);
>>>>>>> 428a11226cadd6b45b8e8cf3bb2f7b61af4d1fde:static/js/apps/game/landfliip_map.js
            svg = document.createElementNS(namespace, 'svg');
            svg.setAttribute('viewBox', `0 0 ${width} ${height}`);
            svg.setAttribute('role', 'group');
            tiles = new Map();
            owners = new Map();
            container.replaceChildren(svg);

            for (let r = 0; r <= 2 * mapRadius; r += 1) {
                const axialR = r - mapRadius;
                for (let q = 0; q <= 2 * mapRadius; q += 1) {
                    const axialQ = q - mapRadius;
                    if (
                        Math.max(
                            Math.abs(axialQ),
                            Math.abs(axialR),
                            Math.abs(axialQ + axialR)
                        ) > mapRadius
                    ) {
                        continue;
                    }
                    const x = width / 2 + horizontal * (axialQ + axialR / 2);
                    const y = height / 2 + 1.5 * tileRadius * axialR;
                    const group = document.createElementNS(namespace, 'g');
                    group.setAttribute('class', 'landflip-tile');
                    const points = [];
                    for (let index = 0; index < 6; index += 1) {
                        const angle = (Math.PI / 180) * (60 * index - 30);
                        points.push(
                            (x + tileRadius * Math.cos(angle)) + ',' +
                            (y + tileRadius * Math.sin(angle))
                        );
                    }
                    const polygon = document.createElementNS(namespace, 'polygon');
                    polygon.setAttribute('class', 'landflip-tile-shape');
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

    global.LANDFLIP_MAP_SIZES = mapSizes;
    global.createLandflipMapRenderer = createLandflipMapRenderer;
})(window);
