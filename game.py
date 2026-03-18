import pygame
import os
import sys
import math
import random
import json

# paths
ASSETS_DIR = os.path.join(os.path.dirname(__file__), 'assets')
IMAGE_DIR = os.path.join(os.path.dirname(__file__), 'assets/images')
SOUND_DIR = os.path.join(os.path.dirname(__file__), 'assets/sounds')

# --- Hilfsklassen ---
# Button-Klasse
class Button:
    def __init__(self, x, y, w, h, label, color=(80, 80, 200)):
        self.rect = pygame.Rect(x, y, w, h)
        self.label = label
        self.color = color
        self.hover_color = tuple(min(c + 30, 255) for c in color)
        self.active_color = (200, 80, 80)
        self.active = False

    def draw(self, surface, mouse_pos):
        hovered = self.rect.collidepoint(mouse_pos)
        if self.active:
            color = self.active_color
        elif hovered:
            color = self.hover_color
        else:
            color = self.color
        pygame.draw.rect(surface, color, self.rect, border_radius=8)
        draw_text(surface, self.label, font, (255, 255, 255), center=self.rect.center)

    def is_clicked(self, mouse_pos):
        return self.rect.collidepoint(mouse_pos)
    
# --- pygame setup ---
pygame.init()
screensize = (1280, 720)
screen = pygame.display.set_mode(screensize)
pygame.display.set_caption("A Space Game")
clock = pygame.time.Clock()
running = True
dt = 0
image = pygame.image.load(IMAGE_DIR + '/Andromeda.jpeg')
background_image = pygame.transform.scale(image, screensize)
font = pygame.font.Font(None, 36)

color = (0, 220, 120)

shapes = []
MINER_SIZE    = 7
ORBIT_RADIUS  = 30
half = MINER_SIZE // 2
CORE_SIZE = 7
PLANET_SIZE_MIN = 10
PLANET_SIZE_MAX = 40
SPEED_MIN = 0.001
SPEED_MAX = 0.005
active_tool = None
miner_cost = 5
ressources = 10
energy_used = 0
energy_total = 0
last_tick = 0
followed_planet = None
expeditions = []
show_expedition_popup = False
map = None

# camera movement
offset = [0, 0]
dragging = False
drag_start = (0, 0)
offset_start = [0, 0]
zoom = 1.0

state = "menu"
center = (screensize[0]//2, screensize[1]//2)

# --- Hilfsfunktionen ---
def draw_text(surface, text, font, color, **pos):
    text_surf = font.render(text, True, color)
    text_rect = text_surf.get_rect(**pos)
    surface.blit(text_surf, text_rect)

def distance(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])

# ressources berechnung
def check_ressources(ressources, shapes):
    planets = [shape for shape in shapes if shape["type"] == "planet"]
    miners  = [shape for shape in shapes if shape["type"] == "miner"]
    for miner in miners:
        for planet in planets:
            if distance(miner["position"], planet["position"]) <= planet["radius"] + ORBIT_RADIUS:
                ressources += 1
    return ressources

# energy berechnung
def used_energy(shapes):
    miners = [shape for shape in shapes if shape["type"] == "miner"]
    return len(miners)

def total_energy(shapes):
    cores = [shape for shape in shapes if shape["type"] == "core"]
    return len(cores) * 2

# Verbindet Miner mit dem nächsten Core und zeichnet Linien dazwischen
def connect_core(surface, shapes, offset):
    cores = [(shape["position"], world_to_screen(shape["position"])) for shape in shapes if shape["type"] == "core"]
    miners = [(shape["position"], world_to_screen(shape["position"])) for shape in shapes if shape["type"] == "miner"]
    for miner_world, miner_screen in miners:
        if not cores:
            break
        nearest_screen = min(cores, key=lambda c: distance(miner_world, c[0]))[1]
        pygame.draw.line(surface, (180, 180, 255), miner_screen, nearest_screen, 1)
    for i, (world_a, screen_a) in enumerate(cores):
        others = [(w, s) for j, (w, s) in enumerate(cores) if j != i]
        if not others:
            break
        # nach distanz sortieren, ersten 2 nehmen
        nearest_two = sorted(others, key=lambda c: distance(world_a, c[0]))[:2]
        for _, nearest_screen in nearest_two:
            pygame.draw.line(surface, (255, 200, 80), screen_a, nearest_screen, 1)

# Prüft ob eine Position nicht überlappt
def placement_valid(pos):
    for shape in shapes:
        if distance(pos, shape["position"]) < 50:
            return False
    return True

# draw core
def draw_diamond(surface, color, center, size, outer_line):
    x, y = center
    points = [
        (x,        y - size),  # oben
        (x + size, y),         # rechts
        (x,        y + size),  # unten
        (x - size, y),         # links
    ]
    pygame.draw.polygon(surface, color, points, outer_line)

def world_to_screen(pos):
    return (int(pos[0] * zoom + offset[0]), int(pos[1] * zoom + offset[1]))

# Berechnet die Orbitgeschwindigkeit basierend auf der aktuellen Entfernung zum Zentrum (kepler'sches Gesetz)
def orbital_speed(shape):
    dx = shape["position"][0] - shape["center"][0]
    dy = shape["position"][1] - shape["center"][1]
    current_distance = math.hypot(dx, dy)
    
    # durchschnittlicher radius als referenz
    avg_radius = (shape["radius_x"] + shape["radius_y"]) / 2
    
    # näher = schneller, weiter = langsamer
    return shape["speed"] * (avg_radius / current_distance)

# findet den nächsten Planeten zu einer gegebenen Position
def nearest_planet(world_pos):
    planets = [s for s in shapes if s["type"] == "planet"]
    if not planets:
        return None
    return min(planets, key=lambda p: distance(world_pos, p["position"]))

# Berechnung der Position des prefabs
def update_preview(mouse_pos):
    if not active_tool or not shapes:
        return
    world_pos = ((mouse_pos[0] - offset[0]) / zoom, (mouse_pos[1] - offset[1]) / zoom)
    planet = nearest_planet(world_pos)
    shape = shapes[-1]

    if active_tool == "planet" and shape["type"] == "planet":
        dx = world_pos[0] - center[0]
        dy = world_pos[1] - center[1]
        shape["radius_x"] = abs(dx)
        shape["radius_y"] = abs(dy)
        shape["angle"] = math.atan2(dy, dx)
        shape["position"] = world_pos

    elif active_tool == "miner" and shape["type"] == "miner" and planet:
        dx = world_pos[0] - planet["position"][0]
        dy = world_pos[1] - planet["position"][1]
        shape["radius"] = math.hypot(dx, dy)
        shape["angle"] = math.atan2(dy, dx)
        shape["orbit_center"] = planet
        shape["position"] = world_pos

    elif active_tool == "core" and shape["type"] == "core" and planet:
        dx = world_pos[0] - planet["position"][0]
        dy = world_pos[1] - planet["position"][1]
        shape["radius"] = math.hypot(dx, dy)
        shape["angle"] = math.atan2(dy, dx)
        shape["orbit_center"] = planet
        shape["position"] = world_pos

def deactivate_tool():
    global active_tool
    if active_tool and shapes and shapes[-1]["type"] == active_tool:
        shapes.pop()
    active_tool = None

# Laden eines Systems aus json
def load_solar_system(filepath, center):
    if filepath:
        with open(filepath, "r") as f:
            data = json.load(f)

        loaded_shapes = []
        for p in data["planets"]:
            angle = p["start_angle"]
            x = center[0] + math.cos(angle) * p["orbit_radius_x"]
            y = center[1] + math.sin(angle) * p["orbit_radius_y"]
            loaded_shapes.append({
                "type": "planet",
                "name": p["name"],
                "position": (x, y),
                "center": center,
                "radius": p["radius"],
                "color": tuple(p["color"]),
                "radius_x": p["orbit_radius_x"],
                "radius_y": p["orbit_radius_y"],
                "angle": angle,
                "speed": p["speed"]
            })
        return data["sun"], loaded_shapes

# buttons
miner_button = Button(10, 10, 150, 30, "Miner")
planet_button = Button(10, 50, 150, 30, "Planet")
core_button = Button(10, 90, 150, 30, "Core")
expedition_button = Button(10, 130, 150, 30, "Expedition")
buttons = [miner_button, planet_button, core_button, expedition_button]
planets = [s for s in shapes if s["type"] == "planet"]
planet_buttons = []
for i, p in enumerate(planets):
    planet_buttons.append(Button(1150, 10 + i * 40, 120, 30, p.get("name", f"Planet {i}")))

# expedition Funktion
def draw_expedition_popup(screen, mouse_pos, followed_planet, shapes, events):
    global show_expedition_popup, expeditions

    # Hintergrund-Overlay
    overlay = pygame.Surface(screensize, pygame.SRCALPHA)
    overlay.fill((0, 0, 0, 160))
    screen.blit(overlay, (0, 0))

    # Popup-Box
    box_w, box_h = 400, 80
    planets = [s for s in shapes if s["type"] == "planet" and s is not followed_planet]
    box_h += len(planets) * 45
    box_x = screensize[0] // 2 - box_w // 2
    box_y = screensize[1] // 2 - box_h // 2
    pygame.draw.rect(screen, (30, 30, 60), (box_x, box_y, box_w, box_h), border_radius=12)
    pygame.draw.rect(screen, (100, 100, 200), (box_x, box_y, box_w, box_h), 2, border_radius=12)

    draw_text(screen, "Expedition starten nach:", font, (255, 255, 255),
              center=(screensize[0] // 2, box_y + 30))

    planet_buttons_popup = []
    for i, planet in enumerate(planets):
        btn = Button(box_x + 50, box_y + 60 + i * 45, box_w - 100, 35,
                     planet.get("name", f"Planet {i}"), color=(60, 80, 160))
        btn.draw(screen, mouse_pos)
        planet_buttons_popup.append((btn, planet))

    # Schließen-Button
    close_btn = Button(box_x + box_w - 40, box_y + 5, 35, 35, "X", color=(160, 60, 60))
    close_btn.draw(screen, mouse_pos)

    for event in events:
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if close_btn.is_clicked(mouse_pos):
                show_expedition_popup = False
            for btn, target_planet in planet_buttons_popup:
                if btn.is_clicked(mouse_pos):
                    expeditions.append({
                        "position": list(followed_planet["position"]),
                        "target": target_planet,
                        "speed": 1.5,
                        "arrived": False
                    })
                    show_expedition_popup = False

def update_and_draw_expeditions(screen, expeditions):
    for exp in expeditions:
        if exp["arrived"]:
            continue

        tx, ty = exp["target"]["position"]
        ex, ey = exp["position"]
        dx, dy = tx - ex, ty - ey
        dist = math.hypot(dx, dy)

        if dist < exp["speed"] * 2:
            exp["arrived"] = True
            exp["position"] = [tx, ty]
        else:
            exp["position"][0] += dx / dist * exp["speed"]
            exp["position"][1] += dy / dist * exp["speed"]

        # Linie zum Zielplaneten
        screen_pos = world_to_screen(exp["position"])
        target_screen = world_to_screen(exp["target"]["position"])
        pygame.draw.line(screen, (255, 160, 0), screen_pos, target_screen, 1)

        # Expeditions-Objekt (kleines Dreieck)
        ex_s, ey_s = screen_pos
        angle_to_target = math.atan2(ty - ey, tx - ex)
        size = 6 * zoom
        points = [
            (ex_s + math.cos(angle_to_target) * size,
             ey_s + math.sin(angle_to_target) * size),
            (ex_s + math.cos(angle_to_target + 2.4) * size,
             ey_s + math.sin(angle_to_target + 2.4) * size),
            (ex_s + math.cos(angle_to_target - 2.4) * size,
             ey_s + math.sin(angle_to_target - 2.4) * size),
        ]
        pygame.draw.polygon(screen, (255, 220, 80), points)

# --- Hauptfunktionen ---
# --- Menü ---
def draw_menu(screen, mouse_pos, events):
    global map
    screen.fill((30, 30, 60))
    draw_text(screen, "A Space Game", font, (255, 255, 255), center=(screensize[0]//2, screensize[1]//2 - 50))
    start_button = Button(screensize[0]//2 - 50, screensize[1]//2 + 10, 100, 40, "Start")
    tutorial_button = Button(screensize[0]//2 - 50, screensize[1]//2 + 60, 100, 40, "Tutorial")
    start_button.draw(screen, mouse_pos)
    tutorial_button.draw(screen, mouse_pos)

    for event in events:
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if start_button.is_clicked(mouse_pos):
                map = "our_solar_system"
                return "game"
            if tutorial_button.is_clicked(mouse_pos):
                map = "tutorial_system"
                return "game"
    return "menu"

# --- Spiel ---
def draw_game(screen, mouse_pos, events):
    global active_tool, ressources, dragging, drag_start, offset_start, last_tick, energy_used, energy_total, center, zoom, PLANET_SIZE_MIN, PLANET_SIZE_MAX, SPEED_MIN, SPEED_MAX, sun_data, followed_planet, show_expedition_popup  
    mouse_pos = pygame.mouse.get_pos()
    now = pygame.time.get_ticks()
    
    # --- events
    for event in events:
        if event.type == pygame.QUIT:
            pygame.quit(); sys.exit()
        
        # Dragging mit rechter Maustaste
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 3:
            dragging = True
            drag_start = event.pos
            offset_start = offset[:]
        if event.type == pygame.MOUSEBUTTONUP and event.button == 3:
            dragging = False
        if event.type == pygame.MOUSEMOTION and dragging:
            offset[0] = offset_start[0] + (mouse_pos[0] - drag_start[0])
            offset[1] = offset_start[1] + (mouse_pos[1] - drag_start[1])
        
        # Zoom mit Mausrad
        if event.type == pygame.MOUSEWHEEL:
            zoom_prev = zoom
            # zoom wird immer zwischen 0.2 und 8.0, 0.1 dient der Zoomschritte
            zoom = max(0.05, min(8.0, zoom + event.y * 0.1))
            if followed_planet:
                # zoom auf den gefolgten planeten zentrieren
                px, py = followed_planet["position"]
                offset[0] = screensize[0] // 2 - px * zoom
                offset[1] = screensize[1] // 2 - py * zoom
            else:
                mx, my = mouse_pos
                offset[0] = mx - (mx - offset[0]) * (zoom / zoom_prev)
                offset[1] = my - (my - offset[1]) * (zoom / zoom_prev)
        
        # Tool platzieren mit linker Maustaste
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            on_button = any(b.is_clicked(mouse_pos) for b in buttons) or any(b.is_clicked(mouse_pos) for b in planet_buttons)
            world_pos = ((mouse_pos[0] - offset[0]) / zoom, (mouse_pos[1] - offset[1]) / zoom)
            planet = nearest_planet(world_pos)

            if miner_button.is_clicked(mouse_pos):
                deactivate_tool()
                if active_tool != "miner":
                    active_tool = "miner"
                    if planet:
                        dx = world_pos[0] - planet["position"][0]
                        dy = world_pos[1] - planet["position"][1]
                        r = math.hypot(dx, dy)
                        start_angle = math.atan2(dy, dx)
                        shapes.append({
                            "type": "miner",
                            "position": world_pos,
                            "orbit_center": planet,
                            "radius": r,
                            "angle": start_angle,
                            "speed": SPEED_MIN
                        })

            elif planet_button.is_clicked(mouse_pos):
                deactivate_tool()
                if active_tool != "planet":
                    active_tool = "planet"
                    dx = world_pos[0] - center[0]
                    dy = world_pos[1] - center[1]
                    start_angle = math.atan2(dy, dx)
                    shapes.append({
                        "type": "planet",
                        "position": world_pos,
                        "center": center,
                        "radius": random.randint(PLANET_SIZE_MIN, PLANET_SIZE_MAX),
                        "radius_x": abs(dx),
                        "radius_y": abs(dy),
                        "angle": start_angle,
                        "speed": random.uniform(SPEED_MIN, SPEED_MAX)
                    })

            elif core_button.is_clicked(mouse_pos):
                deactivate_tool()
                if active_tool != "core":
                    active_tool = "core"
                    if planet:
                        dx = world_pos[0] - planet["position"][0]
                        dy = world_pos[1] - planet["position"][1]
                        r = math.hypot(dx, dy)
                        start_angle = math.atan2(dy, dx)
                        shapes.append({
                            "type": "core",
                            "position": world_pos,
                            "orbit_center": planet,
                            "radius": r,
                            "angle": start_angle,
                            "speed": SPEED_MIN
                        })

            elif not on_button and active_tool:
                # shape bereits in liste – position auf klickpos aktualisieren
                if active_tool == "miner" and planet and ressources >= miner_cost and used_energy(shapes) < total_energy(shapes):
                    ressources -= miner_cost
                    dx = world_pos[0] - planet["position"][0]
                    dy = world_pos[1] - planet["position"][1]
                    shapes[-1]["radius"] = math.hypot(dx, dy)
                    shapes[-1]["angle"] = math.atan2(dy, dx)
                    shapes[-1]["orbit_center"] = planet
                    shapes[-1]["position"] = world_pos
                    active_tool = None

                elif active_tool == "planet":
                    dx = world_pos[0] - center[0]
                    dy = world_pos[1] - center[1]
                    start_angle = math.atan2(dy, dx)
                    shapes[-1]["radius_x"] = abs(dx)
                    shapes[-1]["radius_y"] = abs(dy)
                    shapes[-1]["angle"] = start_angle
                    shapes[-1]["position"] = world_pos
                    active_tool = None

                elif active_tool == "core" and planet:
                    dx = world_pos[0] - planet["position"][0]
                    dy = world_pos[1] - planet["position"][1]
                    shapes[-1]["radius"] = math.hypot(dx, dy)
                    shapes[-1]["angle"] = math.atan2(dy, dx)
                    shapes[-1]["orbit_center"] = planet
                    shapes[-1]["position"] = world_pos
                    active_tool = None
            elif not on_button and not active_tool:
                world_pos = ((mouse_pos[0] - offset[0]) / zoom, (mouse_pos[1] - offset[1]) / zoom)
                clicked_planet = None
                for shape in shapes:
                    if shape["type"] == "planet":
                        if distance(world_pos, shape["position"]) <= shape["radius"]:
                            clicked_planet = shape
                            break
                
                if clicked_planet:
                    followed_planet = clicked_planet
                else:
                    followed_planet = None
            
            elif expedition_button.is_clicked(mouse_pos):
                if followed_planet:
                    show_expedition_popup = True

            for i, pb in enumerate(planet_buttons):
                if pb.is_clicked(mouse_pos):
                    planets = [s for s in shapes if s["type"] == "planet"]
                    if i < len(planets):
                        followed_planet = planets[i]
                    break
            

        # Tool deaktivieren mit Escape und löschen der Vorschau
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            deactivate_tool()
            followed_planet = None

    # Aktiv-Status der Buttons setzen
    miner_button.active = active_tool == "miner"
    planet_button.active = active_tool == "planet"
    core_button.active = active_tool == "core"

    # energy
    energy_used = used_energy(shapes)
    energy_total = total_energy(shapes)

    # ressources alle 1s aktualisieren
    if now - last_tick >= 1000:
        ressources = check_ressources(ressources, shapes)
        last_tick = now
    
    update_preview(mouse_pos)

    if followed_planet:
        px, py = followed_planet["position"]
        offset[0] = screensize[0] // 2 - px * zoom
        offset[1] = screensize[1] // 2 - py * zoom
    
    # --- zeichnen der Elemente ---
    # Hintergrund
    screen.blit(background_image, (0, 0))

    # sonne zeichnen
    pygame.draw.circle(screen, tuple(sun_data["color"]), world_to_screen(center), int(sun_data["radius"] * zoom))

    # Alle Formen zeichnen (zuerst Planetenpos updaten, sodass die Referenz der Gebäude funkt)
    for shape in shapes:
        # PLANET
        if shape["type"] == "planet":
            shape["angle"] += orbital_speed(shape)
            x = shape["center"][0] + math.cos(shape["angle"]) * shape["radius_x"]
            y = shape["center"][1] + math.sin(shape["angle"]) * shape["radius_y"]
            shape["position"] = (x, y)

    for shape in shapes:
        draw_pos = world_to_screen(shape["position"])
        if shape["type"] == "planet":
            # pygame ist auf 16 bit limitiert, weshalb nur bis dahin gerendert werden kann
            ellipse_w = int(shape["radius_x"] * 2 * zoom)
            ellipse_h = int(shape["radius_y"] * 2 * zoom)
            MAX_RECT = 32000

            if ellipse_w < MAX_RECT and ellipse_h < MAX_RECT:
                orbit_rect = pygame.Rect(
                    world_to_screen((shape["center"][0] - shape["radius_x"], shape["center"][1] - shape["radius_y"])),
                    (ellipse_w, ellipse_h)
                )
                screen_rect = pygame.Rect(0, 0, screensize[0], screensize[1])
                if orbit_rect.colliderect(screen_rect):
                    pygame.draw.ellipse(screen, (60, 60, 100), orbit_rect, 1)
                    pygame.draw.circle(screen, shape.get("color", (0, 200, 255)), draw_pos, int(shape["radius"] * zoom))
                    pygame.draw.circle(screen, (100, 100, 150), draw_pos, int((shape["radius"] + ORBIT_RADIUS) * zoom), 1)                  
        # MINER + CORE
        elif shape["type"] in ("miner", "core"):
            # prefab tool ausklammern, sodass die Platzierung klappt
            is_preview = active_tool and shape is shapes[-1]
            if not is_preview:
                cx = shape["orbit_center"]["position"][0]
                cy = shape["orbit_center"]["position"][1]
                
                # Winkel-Offset zum Planeten speichern beim ersten Frame
                if "angle_offset" not in shape:
                    planet_angle = shape["orbit_center"]["angle"]
                    shape["angle_offset"] = shape["angle"] - planet_angle
                
                # Eigene Rotation hinzufügen (akkumuliert über Zeit)
                shape["angle_offset"] += shape["speed"]
                
                # Finale Position = Planetenwinkel + eigener Offset
                final_angle = shape["orbit_center"]["angle"] + shape["angle_offset"]
                x = cx + math.cos(final_angle) * shape["radius"]
                y = cy + math.sin(final_angle) * shape["radius"]
                shape["position"] = (x, y)
            
            draw_pos = world_to_screen(shape["position"])
            if shape["type"] == "miner":
                color = (255, 200, 0)
                pygame.draw.rect(screen, color, (draw_pos[0]-int(half*zoom), draw_pos[1]-int(half*zoom), int(MINER_SIZE*zoom), int(MINER_SIZE*zoom)))    
            elif shape["type"] == "core":
                draw_diamond(screen, (200, 80, 80), draw_pos, CORE_SIZE * zoom, 0)

    # Verbindungen zwischen Minern und Core zeichnen
    connect_core(screen, shapes, offset)

    # Buttons zeichnen
    for btn in buttons:
        btn.draw(screen, mouse_pos)
    for btn in planet_buttons:
        btn.draw(screen, mouse_pos)

    # ressources anzeigen
    draw_text(screen, f"Ressourcen: {ressources}", font, (255, 255, 255), topright=(780, 20))
    draw_text(screen, f"Energy genutzt / verfügbar: {energy_used}/{energy_total}", font, (255, 255, 255), topright=(780, 60))
    draw_text(screen, f"Zoom: {zoom:.1f}x", font, (255, 255, 255), topright=(780, 100))

    # expedition
    update_and_draw_expeditions(screen, expeditions)
    if show_expedition_popup:
        if followed_planet:
            draw_expedition_popup(screen, mouse_pos, followed_planet, shapes, events)
        else:
            show_expedition_popup = False

    pygame.display.flip()
    dt = clock.tick(60) / 1000

# Game Loop
while running:
    mouse_pos = pygame.mouse.get_pos()
    events = pygame.event.get()

    for event in events:
        if event.type == pygame.QUIT:
            pygame.quit(); sys.exit()

    if state == "menu":
        state = draw_menu(screen, mouse_pos, events)
    elif state == "game":
        if not shapes:
            sun_data, solar_shapes = load_solar_system(ASSETS_DIR + f"/{map}.json", center)
            shapes.extend(solar_shapes)
        draw_game(screen, mouse_pos, events)

    pygame.display.flip()
    clock.tick(60)