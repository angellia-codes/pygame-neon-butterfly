import argparse
import math as m
import os
import random as r
import time

W, H = 700, 600
BG = (3, 3, 11)
OY = -30
SCALE = 0.9
DRAW_SECONDS = 4.0
FLAP_RATE = 1.25
HALF = 420
TALL = 880

def butterfly(a, scale):
    radius = (m.exp(m.cos(a)) - 2 * m.cos(4 * a) + m.sin(a / 12) ** 5) * scale
    return radius * m.sin(a), radius * m.cos(a) + OY


def mix(first, second, amount):
    return tuple(a + (b - a) * amount for a, b in zip(first, second))


def colour_for(scale):
    if scale < 41:
        return mix((0.32, 0.95, 1.0), (0.22, 0.42, 1.0), scale / 41)
    if scale < 74:
        return mix((0.22, 0.42, 1.0), (0.88, 0.20, 1.0), (scale - 41) / 33)
    k = (scale - 74) / 18
    k = k * k * (3 - 2 * k)
    return mix((0.88, 0.20, 1.0), (0.24, 0.025, 0.42), k)


def make_strokes(seed=12):
    """Identical random sequence to the turtle version (same seed, same order)."""
    rng = r.Random(seed)
    points = sorted(((rng.uniform(0, 2 * m.pi), rng.uniform(3, 92)) for _ in range(5600)),
                    key=lambda p: p[1])
    strokes = []
    for a, scale in points:
        x, y = butterfly(a, scale)
        ang = m.atan2(y - OY, x) + rng.uniform(-0.18, 0.18)
        length = rng.uniform(3, 8)
        col = colour_for(scale)
        width = rng.uniform(0.7, 1.3)
        # to screen space: y down, body centre at (0, 0)
        x1, y1 = x * SCALE, -(y - OY) * SCALE
        x2 = (x + length * m.cos(ang)) * SCALE
        y2 = -(y + length * m.sin(ang) - OY) * SCALE
        core = tuple(int(255 * min(1, c)) for c in mix(col, (1, 1, 1), 0.15))
        strokes.append((x1, y1, x2, y2, core, width))
    return strokes


# ---------------------------------------------------------------- the scene
class NeonButterfly:
    def __init__(self, pygame):
        self.pg = pygame
        self.strokes = make_strokes()
        self.rng = r.Random(5)
        # one surface per wing; the flap squashes each one horizontally
        self.right = pygame.Surface((HALF, TALL))
        self.left = pygame.Surface((HALF, TALL))
        self.stars = [(self.rng.uniform(0, W), self.rng.uniform(0, H), self.rng.uniform(0.2, 1.0),
                       self.rng.uniform(0.5, 3.0), self.rng.uniform(0, 6.28)) for _ in range(170)]
        self.layer = pygame.Surface((W, H))
        self.reset()

    def reset(self):
        self.right.fill((0, 0, 0))
        self.left.fill((0, 0, 0))
        self.drawn = 0
        self.t = 0.0
        self.pos = [W / 2, H / 2 + 40]
        self.sparks = []
        self.spark_acc = 0.0
        self.mouse_t = -99.0
        self.mouse = (W /2, H / 2)

    def _paint(self, upto):
        pg = self.pg
        cy = TALL / 2
        while self.drawn < min(upto, len(self.strokes)):
            x1, y1, x2, y2, col, w = self.strokes[self.drawn]
            for surf, ox in ((self.right, 0), (self.left, HALF)):   # clipped to each half
                a, b = (x1 + ox, y1 + cy), (x2 + ox, y2 + cy)
                if w > 1.1:
                    pg.draw.line(surf, col, a, b, 2)
                else:
                    pg.draw.aaline(surf, col, a, b)
            self.drawn += 1 
   # ---- motion
    def _flap(self, t):
        """Visible wing width (1 = flat open, ~0.2 = nearly closed) and flap speed."""
        amp = 0.0 if t < DRAW_SECONDS else min(1.0, (t - DRAW_SECONDS) / 1.5)
        p = (t * FLAP_RATE) % 1.0
        p += 0.12 * m.sin(2 * m.pi * p)                     # quick downstroke, slower upstroke
        fold = (0.5 - 0.5 * m.cos(2 * m.pi * p)) ** 1.8     # 0 open … 1 closed (mostly open)
        theta = 1.3 * fold * amp
        speed = m.sin(2 * m.pi * p) * amp                   # >0 while closing (upstroke)
        return max(0.08, m.cos(theta)), speed

    def _target(self, t):
        if t - self.mouse_t < 3.0:                          # follow the mouse for a while
            tx, ty = self.mouse
        else:                                               # otherwise wander on a lazy figure-8
            tx = W / 2 + 150 * m.sin(t * 0.37) * min(1, max(0, t - DRAW_SECONDS) / 3)
            ty = H / 2 + 40 + 70 * m.sin(t * 0.74 + 1.0) * min(1, max(0, t - DRAW_SECONDS) / 3)
        return (min(max(tx, 260), W - 260), min(max(ty, 230), H - 200))

    def update(self, dt):
        self.t += dt
        t = self.t
        self._paint(int(len(self.strokes) * min(1.0, t / DRAW_SECONDS)))
        tx, ty = self._target(t)
        k = 1 - m.exp(-dt * 1.6)
        self.pos[0] += (tx - self.pos[0]) * k
        self.pos[1] += (ty - self.pos[1]) * k

        fx, speed = self._flap(t)
        # sparkle dust: shed from the wing edges, more on the downstroke
        if self.drawn > 30:
            self.spark_acc += dt * (30 + 90 * max(0.0, -speed))
            while self.spark_acc >= 1:
                self.spark_acc -= 1
                # only from strokes already drawn, biased toward the outer wing
                x1, y1, _, _, col, _ = self.strokes[self.rng.randrange(self.drawn // 3, self.drawn)]
                bob = 10 * m.sin(t * 2.6)
                sx = self.pos[0] + x1 * fx
                sy = self.pos[1] + y1 + bob
                self.sparks.append([sx, sy, self.rng.uniform(-14, 14), self.rng.uniform(10, 45),
                                    0.0, self.rng.uniform(1.2, 2.8), col, self.rng.choice((1, 1, 2, 2, 3))])
        for s in self.sparks:
            s[4] += dt
            s[0] += s[2] * dt
            s[1] += s[3] * dt
            s[2] *= 0.985
        self.sparks = [s for s in self.sparks if s[4] < s[5]]

    # ---- drawing
    def draw(self, screen):
        pg = self.pg
        t = self.t
        fx, speed = self._flap(t)
        bob = 10 * m.sin(t * 2.6)
        cx, cy = self.pos[0], self.pos[1] + bob
        layer = self.layer
        layer.fill((0, 0, 0))

        # wings: squash each half horizontally around the body → 3-D flap
        wpx = max(2, int(HALF * fx))
        shade = int(150 + 105 * fx)                     # wings dim slightly when edge-on
        for surf, side in ((self.right, 1), (self.left, -1)):
            img = pg.transform.smoothscale(surf, (wpx, TALL))
            if shade < 255:
                img.fill((shade, shade, shade), special_flags=pg.BLEND_RGB_MULT)
            x = cx if side > 0 else cx - wpx
            layer.blit(img, (int(x), int(cy - TALL / 2)), special_flags=pg.BLEND_RGB_ADD)

        # glowing body + antennae (appear once the wings are mostly drawn)
        body_k = max(0.0, min(1.0, (t - DRAW_SECONDS * 0.6) / 1.0))
        if body_k > 0:
            c = tuple(int(v * body_k) for v in (150, 235, 255))
            pg.draw.ellipse(layer, c, (cx - 4, cy - 38, 8, 74))
            pg.draw.ellipse(layer, tuple(int(v * body_k) for v in (230, 250, 255)), (cx - 2, cy - 30, 4, 56))
            sway = 4 * m.sin(t * 3.1)
            for sgn in (-1, 1):
                pts = []
                for i in range(12):
                    u = i / 11
                    pts.append((cx + sgn * (6 + 34 * u + sway * u * u), cy - 34 - 60 * u + 18 * u * u))
                pg.draw.aalines(layer, c, False, pts)
                pg.draw.circle(layer, c, (int(pts[-1][0]), int(pts[-1][1])), 3)

        # sparkle dust
        for x, y, _, _, age, life, col, size in self.sparks:
            k = (1 - age / life) ** 1.5 * (0.6 + 0.4 * m.sin(age * 20 + x))
            c = tuple(int(v * k) for v in col)
            if size == 1:
                layer.set_at((int(x), int(y)), c) if 0 <= x < W and 0 <= y < H else None
            else:
                pg.draw.circle(layer, c, (int(x), int(y)), size - 1)

        # bloom: blurred copies added back on top give the neon glow
        for div, gain in ((5, 150), (14, 120)):
            small = pg.transform.smoothscale(layer, (W // div, H // div))
            glow = pg.transform.smoothscale(small, (W, H))
            glow.fill((gain, gain, gain), special_flags=pg.BLEND_RGB_MULT)
            layer.blit(glow, (0, 0), special_flags=pg.BLEND_RGB_ADD)

        # background stars, then the glowing layer on top
        screen.fill(BG)
        for x, y, b, w, ph in self.stars:
            v = int(20 + 70 * b * (0.5 + 0.5 * m.sin(w * t + ph)))
            screen.set_at((int(x), int(y)), (v, v, min(255, v + 25)))
        screen.blit(layer, (0, 0), special_flags=pg.BLEND_RGB_ADD)


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description="Animated neon butterfly (pygame)")
    ap.add_argument("--fps", type=int, default=60)
    ap.add_argument("--save", default="", help="export to this .mp4 (needs opencv-python)")
    ap.add_argument("--seconds", type=float, default=12.0)
    args = ap.parse_args()

    if args.save:
        os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    import pygame
    pygame.init()

    if args.save:
        import cv2
        fps = 30 if args.fps == 60 else args.fps
        screen = pygame.Surface((W, H))
        scene = NeonButterfly(pygame)
        vw = cv2.VideoWriter(args.save, cv2.VideoWriter_fourcc(*"mp4v"), fps, (W, H))
        for i in range(int(args.seconds * fps)):
            scene.update(1 / fps)
            scene.draw(screen)
            frame = pygame.surfarray.array3d(screen).transpose(1, 0, 2)[..., ::-1]
            vw.write(frame.copy())
            if i % fps == 0:
                print(f"  {i / fps:5.1f}s / {args.seconds:.0f}s")
        vw.release()
        print("Saved", args.save)
        return


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description="Animated neon butterfly (pygame)")
    ap.add_argument("--fps", type=int, default=60)
    ap.add_argument("--save", default="", help="export to this .mp4 (needs opencv-python)")
    ap.add_argument("--seconds", type=float, default=12.0)
    args = ap.parse_args()

    if args.save:
        os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    import pygame
    pygame.init()

    if args.save:
        import cv2
        fps = 30 if args.fps == 60 else args.fps
        screen = pygame.Surface((W, H))
        scene = NeonButterfly(pygame)
        vw = cv2.VideoWriter(args.save, cv2.VideoWriter_fourcc(*"mp4v"), fps, (W, H))
        for i in range(int(args.seconds * fps)):
            scene.update(1 / fps)
            scene.draw(screen)
            frame = pygame.surfarray.array3d(screen).transpose(1, 0, 2)[..., ::-1]
            vw.write(frame.copy())
            if i % fps == 0:
                print(f"  {i / fps:5.1f}s / {args.seconds:.0f}s")
        vw.release()
        print("Saved", args.save)
        return

    screen = pygame.display.set_mode((W, H))
    pygame.display.set_caption("Neon Butterfly")
    scene = NeonButterfly(pygame)
    clock = pygame.time.Clock()
    paused, running = False, True
    while running:
        dt = min(clock.tick(args.fps) / 1000.0, 0.05)
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                running = False
            elif ev.type == pygame.MOUSEMOTION:
                scene.mouse, scene.mouse_t = ev.pos, scene.t
            elif ev.type == pygame.KEYDOWN:
                if ev.key in (pygame.K_ESCAPE, pygame.K_q):
                    running = False
                elif ev.key == pygame.K_SPACE:
                    paused = not paused
                elif ev.key == pygame.K_r:
                    scene.reset()
                elif ev.key == pygame.K_s:
                    name = time.strftime("butterfly_%H%M%S.png")
                    pygame.image.save(screen, name)
                    print("Saved", name)
        if not paused:
            scene.update(dt)
        scene.draw(screen)
        pygame.display.flip()
    pygame.quit()

if __name__ == "__main__":
    main()