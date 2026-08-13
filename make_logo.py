"""Generate the MailWatcher logo: a monochrome envelope + magnifier mark.

Produces assets/MailWatcher.ico (multi-size) for the executable and
web/logo.svg for the in-app header. Run with the project's venv Python.
"""
import math
import os

from PIL import Image, ImageDraw

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
os.makedirs(OUT, exist_ok=True)


def rounded_rect(draw, box, r, fill):
    draw.rounded_rectangle(box, radius=r, fill=fill)


def render(size, bg, fg):
    """Render the mark at a given pixel size (supersampled)."""
    S = size * 4
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    # Rounded-square plate.
    pad = int(S * 0.06)
    rounded_rect(d, [pad, pad, S - pad, S - pad], r=int(S * 0.22), fill=bg)

    # Envelope geometry (upper-left area).
    ex0, ey0 = S * 0.20, S * 0.28
    ex1, ey1 = S * 0.72, S * 0.64
    lw = max(2, int(S * 0.028))
    d.rounded_rectangle([ex0, ey0, ex1, ey1], radius=int(S * 0.03), outline=fg, width=lw)
    # Envelope flap (triangle from top corners to center).
    cx = (ex0 + ex1) / 2
    flap_y = ey0 + (ey1 - ey0) * 0.42
    d.line([(ex0, ey0), (cx, flap_y)], fill=fg, width=lw, joint="curve")
    d.line([(cx, flap_y), (ex1, ey0)], fill=fg, width=lw, joint="curve")

    # Magnifier (lower-right, overlapping the envelope corner).
    r = S * 0.16
    mcx, mcy = S * 0.66, S * 0.66
    glw = max(2, int(S * 0.032))
    # Knockout ring so the magnifier reads clearly over the envelope.
    d.ellipse([mcx - r - glw, mcy - r - glw, mcx + r + glw, mcy + r + glw], fill=bg)
    d.ellipse([mcx - r, mcy - r, mcx + r, mcy + r], outline=fg, width=glw)
    # Handle.
    ang = math.radians(45)
    hx0, hy0 = mcx + r * math.cos(ang), mcy + r * math.sin(ang)
    hx1, hy1 = mcx + (r + S * 0.14) * math.cos(ang), mcy + (r + S * 0.14) * math.sin(ang)
    d.line([(hx0, hy0), (hx1, hy1)], fill=fg, width=int(glw * 1.3))

    return img.resize((size, size), Image.LANCZOS)


def main():
    bg = (17, 18, 20, 255)      # near-black plate
    fg = (245, 246, 248, 255)   # off-white mark
    sizes = [16, 24, 32, 48, 64, 128, 256]
    imgs = [render(s, bg, fg) for s in sizes]
    ico = os.path.join(OUT, "MailWatcher.ico")
    imgs[-1].save(ico, sizes=[(s, s) for s in sizes],
                  append_images=imgs[:-1])
    # A PNG for embedding as a favicon data URI in the UI.
    render(256, bg, fg).save(os.path.join(OUT, "logo.png"))
    print("wrote", ico)


if __name__ == "__main__":
    main()
