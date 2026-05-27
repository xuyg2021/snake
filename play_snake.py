"""
AI 自动玩贪吃蛇 —— 安全 BFS 寻路 + 追尾保命。

核心思路：
1. BFS 找最短路径到食物
2. 模拟吃下去，检查吃完后蛇头能否到达尾部
3. 不能到达 → 放弃食物，改为追尾巴保命
4. 追尾也失败 → 随机逃生

用法:
    python play_snake.py
"""

import time
import sys
import random
from collections import deque
from playwright.sync_api import sync_playwright

COLS = 20
ROWS = 20

DIRECTIONS = [(0, -1), (0, 1), (-1, 0), (1, 0)]

DIR_TO_KEY = {
    (0, -1): "ArrowUp",
    (0, 1):  "ArrowDown",
    (-1, 0): "ArrowLeft",
    (1, 0):  "ArrowRight",
}


# ---------------------------------------------------------------------------
# 通用 BFS：返回从 start 到 target 的完整路径 [(dx,dy), ...]，无路径返回 None
# ---------------------------------------------------------------------------
def bfs(start, target, obstacles, cols, rows):
    """start/target: (x, y) 元组，obstacles: set of (x, y)，返回路径列表或 None"""
    if start == target:
        return []

    queue = deque()
    queue.append((start[0], start[1], []))  # (x, y, path)
    visited = {start}

    while queue:
        x, y, path = queue.popleft()
        for dx, dy in DIRECTIONS:
            nx, ny = x + dx, y + dy
            if nx < 0 or nx >= cols or ny < 0 or ny >= rows:
                continue
            if (nx, ny) in obstacles:
                continue
            if (nx, ny) in visited:
                continue
            new_path = path + [(dx, dy)]
            if (nx, ny) == target:
                return new_path
            visited.add((nx, ny))
            queue.append((nx, ny, new_path))

    return None


# ---------------------------------------------------------------------------
# 模拟吃食物后蛇的样子（长度 +1，尾部不动）
# ---------------------------------------------------------------------------
def simulate_eat(snake, food_pos):
    """snake: [{"x":...,"y":...}, ...], food_pos: (x, y)，返回虚拟蛇身 [(x,y), ...]"""
    return [food_pos] + [(s["x"], s["y"]) for s in snake]


# ---------------------------------------------------------------------------
# 检测虚拟蛇的新头能否到达尾部
# ---------------------------------------------------------------------------
def can_reach_tail(virtual_snake, cols, rows):
    """virtual_snake: [(x,y), ...]，头部在 index 0，尾部在 index -1"""
    head = virtual_snake[0]
    tail = virtual_snake[-1]
    # 障碍 = 蛇身去掉尾部（尾部在下一 tick 会移动）
    obstacles = set(virtual_snake) - {tail}
    return bfs(head, tail, obstacles, cols, rows) is not None


# ---------------------------------------------------------------------------
# 安全寻路到食物：先找路径，再模拟吃后检测尾部可达性
# ---------------------------------------------------------------------------
def safe_path_to_food(snake, food, cols, rows):
    """返回下一步方向 (dx, dy) 或 None"""
    head = (snake[0]["x"], snake[0]["y"])
    food_pos = (food["x"], food["y"])
    body = {(s["x"], s["y"]) for s in snake}

    # 1. BFS 到食物
    path = bfs(head, food_pos, body, cols, rows)
    if path is None:
        return None

    # 2. 模拟吃下去
    virtual = simulate_eat(snake, food_pos)

    # 3. 检查尾部可达性
    if not can_reach_tail(virtual, cols, rows):
        return None  # 不安全，放弃

    return path[0]


# ---------------------------------------------------------------------------
# 追尾保命：BFS 从蛇头走到蛇尾
# ---------------------------------------------------------------------------
def path_to_tail(snake, cols, rows):
    """返回下一步方向 (dx, dy) 或 None"""
    head = (snake[0]["x"], snake[0]["y"])
    tail = (snake[-1]["x"], snake[-1]["y"])
    body = {(s["x"], s["y"]) for s in snake}
    # 尾部下一 tick 会移走，不算障碍
    obstacles = body - {tail}
    path = bfs(head, tail, obstacles, cols, rows)
    return path[0] if path else None


# ---------------------------------------------------------------------------
# 随机安全方向（兜底）
# ---------------------------------------------------------------------------
def safe_random_direction(snake, current_dir):
    head = snake[0]
    body_set = {(s["x"], s["y"]) for s in snake}
    candidates = []

    for dx, dy in DIRECTIONS:
        if dx == -current_dir["x"] and dy == -current_dir["y"]:
            continue
        nx, ny = head["x"] + dx, head["y"] + dy
        if nx < 0 or nx >= COLS or ny < 0 or ny >= ROWS:
            continue
        if (nx, ny) in body_set:
            continue
        candidates.append((dx, dy))

    return random.choice(candidates) if candidates else (current_dir["x"], current_dir["y"])


# ---------------------------------------------------------------------------
# 页面状态提取
# ---------------------------------------------------------------------------
def extract_state(page):
    return page.evaluate("""() => {
        const s = {
            snake: snake.map(p => ({x: p.x, y: p.y})),
            food: food ? {x: food.x, y: food.y, bonus: food.bonus} : null,
            direction: {x: direction.x, y: direction.y},
            gameState: gameState,
            score: score,
            level: level
        };
        return s;
    }""")


def head_key(head):
    return (head["x"], head["y"])


# ---------------------------------------------------------------------------
# 主循环
# ---------------------------------------------------------------------------
def main():
    html_path = "snake.html"

    print("启动浏览器...")
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        page = browser.new_page(viewport={"width": 500, "height": 600})
        page.goto(f"file:///{__import__('os').path.abspath(html_path)}")
        page.wait_for_timeout(500)

        page.keyboard.press("ArrowRight")
        page.wait_for_timeout(200)

        last_score = 0
        last_head = None
        mode = ""  # 当前策略标签
        print("游戏开始")

        while True:
            state = extract_state(page)

            if state["gameState"] == "over":
                print(f"游戏结束 - 最终得分: {state['score']}")
                break

            if state["gameState"] != "playing":
                page.keyboard.press("ArrowRight")
                page.wait_for_timeout(150)
                continue

            # 得分变化
            if state["score"] != last_score:
                bonus_tag = " [金色!]" if state["food"] and state["food"].get("bonus") else ""
                print(f"得分: {state['score']}  Level: {state['level']}{bonus_tag}")
                last_score = state["score"]

            # 等蛇移动
            hk = head_key(state["snake"][0])
            if last_head is not None and hk == last_head:
                page.wait_for_timeout(20)
                continue
            last_head = hk

            # ---- 决策链 ----
            direction = safe_path_to_food(state["snake"], state["food"], COLS, ROWS)
            if direction is not None:
                new_mode = "[吃食物]"
            else:
                direction = path_to_tail(state["snake"], COLS, ROWS)
                if direction is not None:
                    new_mode = "[追尾]"
                else:
                    direction = safe_random_direction(state["snake"], state["direction"])
                    new_mode = "[随机]"

            if new_mode != mode:
                mode = new_mode
                print(f"策略切换: {mode}")

            page.keyboard.press(DIR_TO_KEY[direction])
            page.wait_for_timeout(10)

        browser.close()


if __name__ == "__main__":
    main()
