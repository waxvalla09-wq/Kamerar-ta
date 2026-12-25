from setuptools import setup

setup(
    name="igdir_gazebo",
    version="1.0.0",
    packages=["igdir_gazebo"],
    data_files=[
        ("share/ament_index/resource_index/packages", ["resource/igdir_gazebo"]),
        ("share/igdir_gazebo", ["package.xml"]),
        ("share/igdir_gazebo/launch", ["launch/world.launch.py"]),
    ],
    entry_points={"console_scripts": ["stones = igdir_gazebo.stones:main"]},
    install_requires=["setuptools"],
    zip_safe=False,
    maintainer="İĞDIR-EXPLORER X",
    maintainer_email="noreply@example.com",
    description="Gazebo dünyaları, rover'ın yerleştirilmesi ve ROS köprüsü",
    license="Belirlenmedi",
)
