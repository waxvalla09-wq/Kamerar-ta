"""Modül denemeleri. Her dosyada `run(r: Report)` bir modülü sanal simülasyonda sınar."""

#: Modül kimliği -> deneme dosyası. Sıra, "Hepsini sına" sırasıdır: kısa olanlar önde
CHECKS = {
    "sensor": "sensor", "kol": "arm", "nav2": "nav2", "slam": "slam", "opencv": "opencv", "kamera": "camera", "telemetri": "telemetry", "ros2": "ros2", "merak5": "merak5", "python": "python",
}
