"""Engelden kaç

LiDAR'ın gördüğü en yakın engele yaklaşır, bir buçuk metre kala durur ve boş olan yana döner. Boşluk grafiğe çizilir.
"""

import rover


def nearest():
    """Bir adımdan uzaktaki en yakın engelin yönü (derece)."""
    seen = [r for r in rover.scan() if r.distance and r.distance > 2]
    return min(seen, key=lambda r: r.distance).angle if seen else 60


def open_side():
    """Sol önü daha boşsa 1, sağ önü daha boşsa -1."""
    left = min(r.distance or 12 for r in rover.scan() if 20 < r.angle < 90)
    right = min(r.distance or 12 for r in rover.scan() if -90 < r.angle < -20)
    return 1 if left > right else -1


for trip in range(4):
    rover.turn(nearest())
    end = rover.time() + 40
    while rover.front() > 1.5 and rover.time() < end:
        rover.plot("Öndeki boşluk (m)", rover.front())
        rover.drive(0.3, 0.0, 0.5)
    side = open_side()
    print(f"{trip + 1}. engel {rover.front():.1f} m önde, {'sola' if side > 0 else 'sağa'} dönülüyor")
    rover.turn(90 * side)
    rover.move(4)

print(f"Kalan batarya: yüzde {rover.battery().percent}")
