"""The touchpad steps' moving picture: fingers appear on a drawn touchpad, tap, press or slide, then disappear."""
import math

from gi.repository import Gtk

WIDTH, HEIGHT = 160, 90         # the drawing's own units; it's scaled to fit the space it gets
PAD = (20, 10, 120, 70)         # x, y, width, height
PAD_ABOVE_BUTTONS = (20, 6, 120, 56)
BUTTONS = {"left": (20, 66, 58, 18), "right": (82, 66, 58, 18)}
CORNERS = {"right": (100, 62, 40, 18), "left": (20, 62, 40, 18)}
EDGE = (124, 14, 12, 62)
BLUE, SKIN, SKIN_EDGE = (0.216, 0.541, 0.867), (0.961, 0.769, 0.702), (0.6, 0.235, 0.114)
TAP_SECONDS, SLIDE_SECONDS = 2.2, 2.6
SIZE = (320, 180)                # pixels it asks for, before it's scaled to fit
STILL = 0.4                     # the moment drawn when animations are turned off: fingers down
# Moments in each loop, 0 to 1: fingers fade in, are down (a tap's ring grows), slide up then down, fade out.
FADE_IN, DOWN, SLIDE_TOP, UP, FADE_OUT, SLIDE_OUT = (0.15, 0.25), 0.25, 0.5, 0.6, (0.6, 0.7), (0.7, 0.8)
# Each picture: where the fingers go, and how they move.
PICTURES = {"tap1": ([(80, 45)], "tap"), "tap2": ([(68, 45), (92, 45)], "tap"),
            "press1": ([(80, 45)], "press"), "press2": ([(68, 45), (92, 45)], "press"),
            "corner-right": ([(120, 68)], "corner"), "corner-left": ([(40, 68)], "corner"),
            "button-left": ([(49, 75)], "button"), "button-right": ([(111, 75)], "button"),
            "slide2": ([(68, 45), (92, 45)], "slide"), "edge": ([(130, 45)], "slide")}


def ramp(t, start, end):
    """0 before start, 1 after end, in between a straight line."""
    return min(1.0, max(0.0, (t - start) / (end - start)))


def shown(t):
    """How solid the fingers are at this point of the loop (0 to 1): they appear, stay, then disappear."""
    return ramp(t, *FADE_IN) * (1 - ramp(t, *FADE_OUT))


def pressed(t):
    """How shaded the pressed part is: it darkens while the fingers push down."""
    return 0.35 * ramp(t, 0.3, 0.35) * (1 - ramp(t, 0.55, 0.6))


def ripple(t):
    """The tap ring: its radius and how solid it is."""
    grow = ramp(t, DOWN, UP)
    return 4 + 16 * grow, (0.9 * (1 - grow)) if DOWN <= t <= UP else 0.0


def lift(t):
    """The sliding fingers' height: down, up, then down again, and how solid they are."""
    y = 12 - 24 * ramp(t, DOWN, SLIDE_TOP) if t < SLIDE_TOP else -12 + 24 * ramp(t, SLIDE_TOP, FADE_OUT[1])
    return y, ramp(t, *FADE_IN) * (1 - ramp(t, *SLIDE_OUT))


class TouchpadPicture(Gtk.DrawingArea):
    """Loops one picture, such as "tap2", until set_kind() changes it."""

    def __init__(self, kind="tap1"):
        super().__init__(content_width=SIZE[0], content_height=SIZE[1], hexpand=True)
        self.kind, self.start, self.now = kind, None, 0.0
        self.set_draw_func(self.draw)
        self.add_tick_callback(self.tick)

    def set_kind(self, kind):
        self.kind, self.start = kind, None
        self.queue_draw()

    def tick(self, _widget, clock):
        now = clock.get_frame_time() / 1e6
        self.start = now if self.start is None else self.start
        self.now = now
        self.queue_draw()
        return True

    def moment(self):
        """Where in the loop it is, 0 to 1 (still at STILL when the desktop has animations turned off)."""
        settings = Gtk.Settings.get_default()
        if self.start is None or (settings and not settings.props.gtk_enable_animations):
            return STILL
        seconds = SLIDE_SECONDS if PICTURES[self.kind][1] == "slide" else TAP_SECONDS
        return ((self.now - self.start) % seconds) / seconds

    def draw(self, _area, cr, width, height):
        scale = min(width / WIDTH, height / HEIGHT)
        cr.translate((width - WIDTH * scale) / 2, (height - HEIGHT * scale) / 2)
        cr.scale(scale, scale)
        ink = self.get_color()
        fingers, motion = PICTURES[self.kind]
        t = self.moment()
        draw_pad(cr, self.kind, motion, t, (ink.red, ink.green, ink.blue, 0.4))
        draw_marks(cr, self.kind, motion, t, fingers)
        rise, solid = lift(t) if motion == "slide" else (0, shown(t))
        for x, y in fingers:
            finger(cr, x, y + rise, solid)


def draw_pad(cr, kind, motion, t, outline):
    """The touchpad, and the buttons below it when it has them; the pressed part is shaded."""
    cr.set_line_width(1.5)
    if motion == "button":
        rounded(cr, PAD_ABOVE_BUTTONS, 8)
        stroke(cr, outline)
        for side, box in BUTTONS.items():
            rounded(cr, box, 4)
            if kind.endswith(side):
                shade(cr, (*BLUE, pressed(t)))
            stroke(cr, outline)
        return
    rounded(cr, PAD, 8)
    if motion == "press":
        shade(cr, (*BLUE, pressed(t)))
    stroke(cr, outline)


def draw_marks(cr, kind, motion, t, fingers):
    """The dashed corner or edge, the slide arrow, and a tap's ring."""
    if motion == "corner":
        rounded(cr, CORNERS[kind.split("-")[1]], 4)
        shade(cr, (*BLUE, pressed(t)))
        dashed(cr)
    if kind == "edge":
        rounded(cr, EDGE, 4)
        dashed(cr)
    elif motion == "slide":
        arrow(cr)
    if motion == "tap":
        radius, solid = ripple(t)
        cr.set_line_width(2)
        for x, y in fingers:
            cr.new_sub_path()
            cr.arc(x, y, radius, 0, 2 * math.pi)
        stroke(cr, (*BLUE, solid))


def dashed(cr):
    cr.set_line_width(1.5)
    cr.set_dash([3, 3])
    stroke(cr, (*BLUE, 1))
    cr.set_dash([])


def rounded(cr, box, r):
    x, y, w, h = box
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


def shade(cr, rgba):
    """Fills the path, keeping it for its outline."""
    cr.set_source_rgba(*rgba)
    cr.fill_preserve()


def stroke(cr, rgba):
    cr.set_source_rgba(*rgba)
    cr.stroke()


def arrow(cr):
    """The up-and-down arrow beside the sliding fingers."""
    cr.set_line_width(2)
    for x1, y1, x2, y2 in ((118, 28, 118, 62), (112, 34, 118, 28), (118, 28, 124, 34), (112, 56, 118, 62),
                           (118, 62, 124, 56)):
        cr.move_to(x1, y1)
        cr.line_to(x2, y2)
    stroke(cr, (*BLUE, 1))


def finger(cr, x, y, solid):
    """A fingertip seen from above."""
    if solid <= 0:
        return
    cr.save()
    cr.translate(x, y)
    cr.scale(9, 11)
    cr.arc(0, 0, 1, 0, 2 * math.pi)
    cr.restore()
    cr.set_source_rgba(*SKIN, solid)
    cr.fill_preserve()
    cr.set_line_width(1)
    stroke(cr, (*SKIN_EDGE, solid))
