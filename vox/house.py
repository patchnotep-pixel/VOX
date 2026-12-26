"""복스네 집을 꾸민 모양. 화면(web/house.js)이 보낸 것을 그대로 믿지 않고, 아는 이름과 크기인지 여기서 한 번 더 본다."""
LOOKS = {
    'wall': ('eyes', 'navy', 'violet', 'rose', 'forest', 'night', 'sand', 'snow'),
    'paper': ('plain', 'stripe', 'dot', 'star', 'heart', 'cloud', 'leaf', 'check', 'berry'),
    'floor': ('oak', 'walnut', 'birch', 'blush', 'tile', 'carpet', 'grass', 'space'),
    'quilt': ('eyes', 'blue', 'violet', 'pink', 'green', 'sky', 'yellow', 'cream'),
    'patch': ('none', 'star', 'heart', 'dot'),
    'roof': ('eyes', 'blue', 'violet', 'pink', 'green', 'red', 'orange', 'grey'),
}
FLOOR = ('bed', 'sofa', 'bean', 'chair', 'desk', 'pc', 'tv', 'stand', 'shelf', 'lamp', 'floorlamp', 'mushroom', 'fish', 'plant', 'cactus', 'teddy', 'berry', 'rocket', 'tree', 'gift', 'rug', 'mat')
WALL = ('frame', 'clock', 'garland')
MOST, CELLS, PICTURES = 40, 16, 50             # 가구 수, 한 변의 칸 수, 액자에 넣을 수 있는 그림 수


def _whole(v, top):
    return type(v) is int and 0 <= v < top


def housed(h):
    """맞는 모양이면 필요한 것만 추려서 돌려주고, 아니면 None."""
    if not isinstance(h, dict) or any(not isinstance(h.get(k), str) or h[k] not in names for k, names in LOOKS.items()):
        return None
    things = h.get('things')
    if not isinstance(things, list) or len(things) > MOST:
        return None
    out = []
    for t in things:
        if not isinstance(t, list) or not 4 <= len(t) <= 5 or not isinstance(t[0], str) or t[0] not in FLOOR + WALL:
            return None
        name, x, y, turn = t[:4]
        if any(type(v) not in (int, float) or not 0 <= v <= CELLS for v in (x, y)) or not _whole(turn, 2 if name in WALL else 4):
            return None
        if len(t) == 5 and (name != 'frame' or not _whole(t[4], PICTURES)):
            return None
        out.append([name, round(x, 2), round(y, 2), turn, *t[4:]])
    if sum(t[0] == 'bed' for t in out) != 1:       # 침대는 꼭 하나. 복스가 자야 한다
        return None
    return {**{k: h[k] for k in LOOKS}, 'things': out}
