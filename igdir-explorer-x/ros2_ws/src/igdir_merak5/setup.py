from setuptools import setup

setup(
    name="igdir_merak5",
    version="1.0.0",
    packages=["igdir_merak5"],
    data_files=[
        ("share/ament_index/resource_index/packages", ["resource/igdir_merak5"]),
        ("share/igdir_merak5", ["package.xml"]),
    ],
    install_requires=["setuptools"],
    zip_safe=False,
    maintainer="İĞDIR-EXPLORER X",
    maintainer_email="noreply@example.com",
    description="MERAK-5 görev düğümü: hedef seçimi, navigasyon, numune ve dönüş",
    license="Belirlenmedi",
    entry_points={
        "console_scripts": [
            "mission = igdir_merak5.mission:main",
        ],
    },
)
