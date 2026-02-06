import pygame
import random
import math
import numpy as np
import sys
import time

# --- КОНСТАНТЫ ---
WIDTH, HEIGHT, SIM_WIDTH, FPS = 1450, 850, 1050, 45 
PANEL_X = SIM_WIDTH + 15
C1, C2 = (0, 255, 200), (255, 50, 150)
COLORS = {
    'circle': {'unit': C1, 'zone': (15, 18, 25), 'name': "КРУГИ"},
    'triangle': {'unit': C2, 'zone': (22, 15, 20), 'name': "ТРЕУГОЛЬНИКИ"},
    'grid_big': (30, 30, 45), 'grid_small': (15, 15, 22), 'ui_bg': (8, 8, 12),
    'res_hp': (0, 255, 100), 'res_score': (255, 215, 0), 'res_wpn': (0, 150, 255)
}

INPUT_LABELS = ["Враг X", "Враг Y", "Цель X", "Цель Y", "Здоровье", "Энергия", "Ресурс X", "Ресурс Y", "Sin Угла", "Cos Угла", "Тип Юнит"]
OUTPUT_LABELS = ["Поворот", "Скорость"]

class Brain:
    def __init__(self, weights=None, gen=1):
        self.generation = gen
        if weights:
            self.w1, self.w2, self.w3 = weights
        else:
            # Deep MLP: 11 -> 12 -> 8 -> 2
            self.w1 = np.random.randn(12, 11) * 0.5
            self.w2 = np.random.randn(8, 12) * 0.5
            self.w3 = np.random.randn(2, 8) * 0.5

    def forward(self, x):
        self.l1 = np.tanh(np.dot(self.w1, x))
        self.l2 = np.tanh(np.dot(self.w2, self.l1))
        return np.tanh(np.dot(self.w3, self.l2))

    def mutate(self):
        f = 0.15
        return Brain([
            self.w1 + np.random.randn(12, 11) * f,
            self.w2 + np.random.randn(8, 12) * f,
            self.w3 + np.random.randn(2, 8) * f
        ], self.generation + 1)

class Creature:
    def __init__(self, x, y, team, is_boss=False, brain=None):
        self.x, self.y = float(x), float(y)
        self.team, self.is_boss = team, is_boss
        self.hp = 1200.0 if is_boss else 180.0
        self.max_hp = self.hp
        self.energy = 300.0
        self.lifetime, self.frags = 0, 0
        self.brain = brain if brain else Brain()
        self.angle = random.uniform(0, 6.28)
        self.has_flag = False
        self.target_enemy = None
        self.target_res = None
        self.current_goal_pos = [0, 0] # Для отрисовки линии до цели
        self.last_in = np.zeros(11)
        self.last_out = np.zeros(2)
        self.thought_text = "..."

    def think(self, enemies, flags, bases, dom_val, resources):
        self.lifetime += 1
        et = 'triangle' if self.team == 'circle' else 'circle'
        # Определение текущей целевой точки (флаг противника или своя база)
        tx, ty = (bases[self.team][0] if self.has_flag else flags[et][0], 
                  bases[self.team][1] if self.has_flag else flags[et][1])
        self.current_goal_pos = [tx, ty]
        
        en_rel = [0.0, 0.0]
        if enemies:
            self.target_enemy = min(enemies, key=lambda e: math.hypot(self.x-e.x, self.y-e.y))
            en_rel = [(self.target_enemy.x-self.x)/600, (self.target_enemy.y-self.y)/600]
        
        res_rel = [0.0, 0.0]
        if resources:
            self.target_res = min(resources, key=lambda r: math.hypot(self.x-r['p'][0], self.y-r['p'][1]))
            res_rel = [(self.target_res['p'][0]-self.x)/600, (self.target_res['p'][1]-self.y)/600]

        self.last_in = np.array([*en_rel, (tx-self.x)/600, (ty-self.y)/600, self.hp/self.max_hp, 
                           self.energy/300, *res_rel, math.sin(self.angle), math.cos(self.angle), 
                           1.0 if self.is_boss else 0.0])
        
        self.last_out = self.brain.forward(self.last_in)
        
        if self.has_flag: self.thought_text = "ДОМОЙ С ФЛАГОМ!"
        elif self.hp < 100: self.thought_text = "ИЩУ ЛЕЧЕНИЕ!"
        elif self.energy < 50: self.thought_text = "НУЖЕН ЗАРЯД"
        else: self.thought_text = "В ПОИСКЕ ЦЕЛИ"

        turn = float(self.last_out[0])
        if self.x < 60 or self.x > SIM_WIDTH-60 or self.y < 60 or self.y > HEIGHT-60: turn += 0.4
             
        self.angle += turn * 0.15
        speed_val = (float(self.last_out[1]) + 1.2) * (1.3 if self.is_boss else 2.5)
        self.x = np.clip(self.x + math.cos(self.angle) * speed_val, 20, SIM_WIDTH - 20)
        self.y = np.clip(self.y + math.sin(self.angle) * speed_val, 20, HEIGHT - 20)
        self.energy -= 0.04

def main():
    pygame.init()
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    clock, tick = pygame.time.Clock(), 0
    font = pygame.font.SysFont("Consolas", 18, True)
    small_font = pygame.font.SysFont("Consolas", 11, True)

    stats = {'circle': {'score': 0, 'gen': 1}, 'triangle': {'score': 0, 'gen': 1}}
    bases = {'circle': [120, HEIGHT//2], 'triangle': [SIM_WIDTH-120, HEIGHT//2]}
    flags = {'circle': list(bases['circle']), 'triangle': list(bases['triangle'])}
    flag_holders = {'circle': None, 'triangle': None}
    creatures, resources, bullets = [], [], []

    def spawn_res():
        resources.append({'p': [random.randint(80, SIM_WIDTH-80), random.randint(80, HEIGHT-80)], 't': random.choice(['hp','score','wpn'])})

    def spawn(t, b=None, boss=False):
        creatures.append(Creature(bases[t][0], bases[t][1] + random.randint(-100, 100), t, boss, b))

    for t in ['circle', 'triangle']:
        spawn(t, boss=True)
        for _ in range(12): spawn(t)
    for _ in range(50): spawn_res()

    selected, last_event = None, "DEEP MLP + ЛИНИИ ДО ЦЕЛИ"

    while True:
        tick += 1
        screen.fill(COLORS['ui_bg'])
        overlay.fill((0,0,0,0))
        
        for i in range(0, SIM_WIDTH + 1, 75): pygame.draw.line(screen, (20, 20, 30), (i, 0), (i, HEIGHT), 1)
        for i in range(0, HEIGHT + 1, 75): pygame.draw.line(screen, (20, 20, 30), (0, i), (SIM_WIDTH, i), 1)

        for event in pygame.event.get():
            if event.type == pygame.QUIT: pygame.quit(); sys.exit()
            if event.type == pygame.MOUSEBUTTONDOWN:
                mx, my = pygame.mouse.get_pos()
                selected = next((c for c in creatures if math.hypot(c.x-mx, c.y-my)<35), None)

        if tick % 60 == 0: spawn_res()

        circs, tris = [c for c in creatures if c.team == 'circle'], [c for c in creatures if c.team == 'triangle']
        dom = (len(circs) - len(tris)) / (max(1, len(creatures)))

        for c in creatures[:]:
            enemies = tris if c.team == 'circle' else circs
            c.think(enemies, flags, bases, dom if c.team=='circle' else -dom, resources)
            et = 'triangle' if c.team == 'circle' else 'circle'

            # ПОЛНОЦЕННАЯ ЛИНИЯ ДО ЦЕЛИ (Флаг или База)
            pygame.draw.line(screen, (30, 35, 50), (c.x, c.y), (c.current_goal_pos[0], c.current_goal_pos[1]), 1)

            if c.target_enemy:
                d = math.hypot(c.x-c.target_enemy.x, c.y-c.target_enemy.y)
                if d < 350: pygame.draw.line(overlay, (*COLORS[c.team]['unit'], 35), (c.x, c.y), (c.target_enemy.x, c.target_enemy.y), 1)

            hp_w = int(30 * (c.hp/c.max_hp))
            pygame.draw.rect(screen, (40, 40, 50), (c.x-15, c.y-25, 30, 3))
            pygame.draw.rect(screen, (0, 255, 150) if c.hp/c.max_hp > 0.4 else (255, 50, 80), (c.x-15, c.y-25, max(0, hp_w), 3))
            screen.blit(small_font.render(c.thought_text, 1, (160, 160, 160)), (c.x-30, c.y+15))

            if not c.has_flag and not flag_holders[et] and math.hypot(c.x-flags[et][0], c.y-flags[et][1]) < 40:
                c.has_flag, flag_holders[et] = True, c
                last_event = f"{COLORS[c.team]['name']}: ФЛАГ ВЗЯТ"
            
            if c.has_flag:
                flags[et] = [c.x, c.y]
                if math.hypot(c.x-bases[c.team][0], c.x-bases[c.team][1]) < 60:
                    stats[c.team]['score'] += 350
                    c.has_flag, flag_holders[et] = False, None
                    flags[et] = list(bases[et]); last_event = f"{COLORS[c.team]['name']}: ЗАХВАТ!"

            if tick % 35 == 0 and c.target_enemy and math.hypot(c.x-c.target_enemy.x, c.y-c.target_enemy.y) < 300:
                ang = math.atan2(c.target_enemy.y-c.y, c.target_enemy.x-c.x)
                bullets.append({'p':[c.x, c.y], 'v':[math.cos(ang)*12, math.sin(ang)*12], 't':c.team, 'l':45})

            clr = COLORS[c.team]['unit']; sz = 20 if c.is_boss else 10
            if c.team == 'circle': pygame.draw.circle(screen, clr, (int(c.x), int(c.y)), sz, 2)
            else: pygame.draw.polygon(screen, clr, [(c.x, c.y-sz), (c.x-sz, c.y+sz), (c.x+sz, c.y+sz)], 2)
            
            if c.hp <= 0 or c.energy <= -100:
                if c.has_flag: flag_holders[et] = None; flags[et] = list(bases[et])
                best = max(enemies if enemies else [c], key=lambda x: x.frags + x.lifetime/50)
                stats[c.team]['gen'] = max(stats[c.team]['gen'], best.brain.generation)
                spawn(c.team, best.brain.mutate(), c.is_boss); creatures.remove(c)

        for b in bullets[:]:
            b['p'][0] += b['v'][0]; b['p'][1] += b['v'][1]; b['l'] -= 1
            pygame.draw.circle(screen, (255,255,255), (int(b['p'][0]), int(b['p'][1])), 2)
            for c in creatures:
                if c.team != b['t'] and math.hypot(b['p'][0]-c.x, b['p'][1]-c.y) < 20:
                    c.hp -= 40; b['l'] = 0; break
            if b['l'] <= 0: bullets.remove(b)

        for r in resources[:]:
            rx, ry = int(r['p'][0]), int(r['p'][1])
            pygame.draw.circle(screen, COLORS['res_'+r['t']], (rx, ry), 5)
            for c in creatures:
                if math.hypot(c.x-rx, c.y-ry) < 25:
                    c.hp = min(c.hp + 150, c.max_hp)
                    if r['t'] == 'score': stats[c.team]['score'] += 50
                    elif r['t'] == 'wpn': c.energy += 200
                    resources.remove(r); break

        for t in ['circle', 'triangle']:
            fx, fy = flags[t]
            pygame.draw.rect(screen, COLORS[t]['unit'], (fx-8, fy-22, 16, 12))
            pygame.draw.line(screen, (255,255,255), (fx-8, fy-22), (fx-8, fy+10), 2)

        screen.blit(overlay, (0,0))
        pygame.draw.rect(screen, COLORS['ui_bg'], (SIM_WIDTH, 0, WIDTH-SIM_WIDTH, HEIGHT))
        
        # --- СЧЕТЧИК-ПОЛОСКА В ИНТЕРФЕЙСЕ ---
        bar_x, bar_y, bar_w, bar_h = PANEL_X, 20, 370, 30
        pygame.draw.rect(screen, (30, 30, 45), (bar_x, bar_y, bar_w, bar_h))
        total_sc = stats['circle']['score'] + stats['triangle']['score']
        if total_sc > 0:
            ratio = stats['circle']['score'] / total_sc
            pygame.draw.rect(screen, COLORS['circle']['unit'], (bar_x, bar_y, int(bar_w * ratio), bar_h))
            pygame.draw.rect(screen, COLORS['triangle']['unit'], (bar_x + int(bar_w * ratio), bar_y, bar_w - int(bar_w * ratio), bar_h))
        pygame.draw.rect(screen, (100, 100, 100), (bar_x, bar_y, bar_w, bar_h), 1)

        y_ofs = 70
        for t in ['circle', 'triangle']:
            screen.blit(font.render(f"{COLORS[t]['name']} | SCORE: {stats[t]['score']}", 1, COLORS[t]['unit']), (PANEL_X, y_ofs))
            y_ofs += 40

        if selected and selected in creatures:
            y_n = 160
            screen.blit(font.render(f"DEEP NEURO-MAP (GEN {selected.brain.generation})", 1, (255, 255, 255)), (PANEL_X, y_n))
            layer_x = [PANEL_X + 20, PANEL_X + 130, PANEL_X + 240, PANEL_X + 350]
            # Визуализация Deep MLP (11-12-8-2)
            for i in range(11):
                for j in range(12):
                    w = selected.brain.w1[j][i]
                    col = (0, 255, 150, 60) if w > 0 else (255, 50, 50, 60)
                    pygame.draw.line(screen, col, (layer_x[0]+60, y_n+45+i*20), (layer_x[1], y_n+40+j*18), 1)
            for i in range(12):
                for j in range(8):
                    w = selected.brain.w2[j][i]
                    col = (0, 255, 150, 60) if w > 0 else (255, 50, 50, 60)
                    pygame.draw.line(screen, col, (layer_x[1], y_n+40+i*18), (layer_x[2], y_n+60+j*25), 1)
            for i in range(8):
                for j in range(2):
                    w = selected.brain.w3[j][i]
                    col = (0, 255, 150, 120) if w > 0 else (255, 50, 50, 120)
                    pygame.draw.line(screen, col, (layer_x[2], y_n+60+i*25), (layer_x[3], y_n+130+j*60), 2)

            for i, lbl in enumerate(INPUT_LABELS): screen.blit(small_font.render(lbl, 1, (130, 130, 130)), (layer_x[0], y_n+40+i*20))
            for i, lbl in enumerate(OUTPUT_LABELS): screen.blit(small_font.render(lbl, 1, (255, 215, 0)), (layer_x[3], y_n+125+i*60))

            y_i = HEIGHT - 230
            pygame.draw.rect(screen, (20, 20, 30), (PANEL_X, y_i, 375, 160), border_radius=10)
            screen.blit(font.render(f"ID: {id(selected)%10000} | {selected.thought_text}", 1, (255, 255, 255)), (PANEL_X+15, y_i+15))
            screen.blit(small_font.render(f"HP: {int(selected.hp)} | Energy: {int(selected.energy)}", 1, (200, 200, 200)), (PANEL_X+15, y_i+45))

        screen.blit(small_font.render(f"LOG: {last_event}", 1, (0, 255, 100)), (PANEL_X, HEIGHT-30))
        pygame.display.flip()
        clock.tick(FPS)

if __name__ == "__main__":
    main()
