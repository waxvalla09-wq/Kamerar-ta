from setuptools import setup

setup(
    name="igdir_vision",
    version="1.0.0",
    packages=["igdir_vision"],
    data_files=[
        ("share/ament_index/resource_index/packages", ["resource/igdir_vision"]),
        ("share/igdir_vision", ["package.xml"]),
    ],
    install_requires=["setuptools"],
    zip_safe=False,
    maintainer="İĞDIR-EXPLORER X",
    maintainer_email="noreply@example.com",
    description="Kameralar, stereo derinlik, numune ve kaya algılama",
    license="Belirlenmedi",
    entry_points={
        "console_scripts": [
            "camera = igdir_vision.camera:main",
            "stereo = igdir_vision.stereo:main",
            "detector = igdir_vision.detector:main",
            "look = igdir_vision.look:main",
        ],
    },
)
