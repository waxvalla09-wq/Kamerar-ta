"""En yakın numuneyi al

En yakın hedefe gider, numuneyi alır ve üsse döner.
"""

import math

import rover

x, y, _ = rover.pose()
target = min(rover.targets(), key=lambda t: math.dist((x, y), (t.x, t.y)))
rover.mark(target.x, target.y, "Hedef")
print(f"{target.id} hedefi: {target.kind}, {math.dist((x, y), (target.x, target.y)):.1f} m uzakta")

sample = rover.sample(target.id)
print(f"Beklenen değer {target.expected}, ölçülen değer {sample.value}")

rover.goto(*rover.home)
print(f"Harcanan enerji: {rover.battery().used_wh:.2f} Wh")
