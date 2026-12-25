"""Kare çiz

Rover üç metrelik bir kare çizer ve başladığı yere ne kadar yakın döndüğünü yazar.
"""

import math

import rover

start = rover.pose()
for side in range(4):
    gone = rover.move(3)
    turned = rover.turn(90)
    print(f"{side + 1}. kenar: {gone:.2f} m, dönüş {turned:.1f} derece")

end = rover.pose()
print(f"Başlangıçtan uzaklık: {math.dist(start[:2], end[:2]) * 100:.0f} cm")
