from setuptools import setup

setup(
    name="igdir_arm",
    version="1.0.0",
    packages=["igdir_arm"],
    data_files=[
        ("share/ament_index/resource_index/packages", ["resource/igdir_arm"]),
        ("share/igdir_arm", ["package.xml"]),
    ],
    install_requires=["setuptools"],
    zip_safe=False,
    maintainer="İĞDIR-EXPLORER X",
    maintainer_email="noreply@example.com",
    description="Robotik kol: numune alma eylemi",
    license="Belirlenmedi",
    entry_points={
        "console_scripts": [
            "arm = igdir_arm.arm:main",
        ],
    },
)
