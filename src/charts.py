import pygame


def temperature(surface, rect, values, color):
    valid = [v for v in values if v is not None]
    if len(valid) < 2:
        return
    low, high = min(valid)-2, max(valid)+2
    previous = None
    for i, value in enumerate(values):
        if value is None:
            previous = None
            continue
        point = (rect.x + int(i * rect.width / max(1, len(values)-1)),
                 rect.bottom-int((value-low)/(high-low)*rect.height))
        if previous:
            pygame.draw.line(surface, color, previous, point, 3)
        pygame.draw.circle(surface, color, point, 3)
        previous = point
