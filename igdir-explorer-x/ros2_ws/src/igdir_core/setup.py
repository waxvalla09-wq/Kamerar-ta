from setuptools import setup

setup(
    name="igdir_core",
    version="1.0.0",
    packages=["igdir", "igdir.core", "igdir.robot"],
    package_data={"igdir": ["data/rover_spec.json", "data/rover.yaml", "data/wiring.json", "data/vision.onnx", "data/vision_metrics.json"]},
    data_files=[
        ("share/ament_index/resource_index/packages", ["resource/igdir_core"]),
        ("share/igdir_core", ["package.xml"]),
    ],
    install_requires=["setuptools"],
    zip_safe=False,
    maintainer="İĞDIR-EXPLORER X",
    maintainer_email="noreply@example.com",
    description="Platformla ortak çekirdek: MERAK-5, planlayıcı, kinematik, görüntü ve kontrol kartı sürücüsü",
    license="Belirlenmedi",
)
