from setuptools import setup

setup(
    name="igdir_base",
    version="1.0.0",
    packages=["igdir_base"],
    data_files=[
        ("share/ament_index/resource_index/packages", ["resource/igdir_base"]),
        ("share/igdir_base", ["package.xml"]),
    ],
    install_requires=["setuptools"],
    zip_safe=False,
    maintainer="İĞDIR-EXPLORER X",
    maintainer_email="noreply@example.com",
    description="Donanım düğümü: motorlar, servolar, IMU, batarya ve acil durdurma",
    license="Belirlenmedi",
    entry_points={
        "console_scripts": [
            "base = igdir_base.base:main",
        ],
    },
)
