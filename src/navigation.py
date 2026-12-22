import pygame


class Navigation:
    def __init__(self):
        self.page = 0
        self.start = None

    def event(self, event):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self.start = event.pos
        if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            start, self.start = self.start, None
            if start and abs(event.pos[0] - start[0]) > 90 and abs(event.pos[1]-start[1]) < 70:
                self.page = (self.page + (1 if event.pos[0] < start[0] else -1)) % 4
                return None
            return event.pos
        return None
