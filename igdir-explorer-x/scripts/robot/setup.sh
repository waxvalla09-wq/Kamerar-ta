#!/usr/bin/env bash
# Rover bilgisayarını kurar: ROS 2 Jazzy, sürücüler, çalışma alanı ve açılış hizmeti.
#
#   ./scripts/robot/setup.sh           rover bilgisayarı (Raspberry Pi 5)
#   ./scripts/robot/setup.sh --pc      geliştirme bilgisayarı, Gazebo ve RViz de kurulur
#   ./scripts/robot/setup.sh --liste   yalnız ne kuracağını yazar
#
# Yeniden çalıştırmak zararsızdır, eksik olanı tamamlar. Platformun kendisi (web arayüzü) bu betikle kurulmaz.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
ws="$root/ros2_ws"
ros=/opt/ros/jazzy
user="$(id -un)"
pc=0 ask=1 list=0
for a in "$@"; do
  case "$a" in
    --pc) pc=1 ;;
    --evet) ask=0 ;;
    --liste) list=1 ;;
    *) sed -n '2,9p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 2 ;;
  esac
done

system=(build-essential cmake curl git v4l-utils python3-numpy python3-opencv python3-psutil python3-scipy python3-serial python3-yaml)
packages=(
  ros-jazzy-ros-base python3-colcon-common-extensions
  ros-jazzy-navigation2 ros-jazzy-slam-toolbox ros-jazzy-robot-localization ros-jazzy-laser-filters
  ros-jazzy-rplidar-ros ros-jazzy-camera-calibration ros-jazzy-rosbridge-server
  ros-jazzy-tf2-geometry-msgs ros-jazzy-teleop-twist-keyboard
)
((pc)) && packages+=(ros-jazzy-desktop ros-jazzy-ros-gz ros-jazzy-joint-state-publisher-gui)

say() { printf '\n\033[1m%s\033[0m\n' "$*"; }
fail() { printf '\n%s\n' "$*" >&2; exit 1; }

# shellcheck disable=SC1091
. /etc/os-release
say "Kurulacaklar"
echo "  Ubuntu paketleri : ${system[*]}"
echo "  ROS 2 paketleri  : ${packages[*]}"
echo "  ROS paket kaynağı: packages.ros.org (ros2-apt-source)"
echo "  Yetki grupları   : $user kullanıcısı dialout ve video gruplarına eklenir (seri port ve kamera)"
echo "  Çalışma alanı    : $ws derlenir"
((pc)) || echo "  Açılış hizmeti   : igdir-rover eklenir, ama açılmaz"
echo "  Ayar dosyası     : ~/.config/igdir/rover.yaml, yoksa oluşturulur"
((list)) && exit 0

[[ "${ID:-}" == ubuntu && "${VERSION_ID:-}" == 24.04 ]] || fail "ROS 2 Jazzy'nin hazır paketleri Ubuntu 24.04 içindir. Bu bilgisayarda ${PRETTY_NAME:-bilinmeyen bir sistem} var."
[[ $EUID -ne 0 ]] || fail "Betiği root olarak değil, rover'ı çalıştıracak kullanıcıyla başlatın. Gerektiğinde parolanızı sudo sorar."
if ((ask)); then
  read -r -p "Devam edilsin mi? [e/H] " answer
  [[ "$answer" == [eE]* ]] || fail "Kurulum başlamadı, hiçbir şey değişmedi."
fi

say "1/5 Sistem paketleri"
sudo apt-get update
sudo apt-get install -y software-properties-common "${system[@]}"
sudo add-apt-repository -y universe

if [[ ! -e /etc/apt/sources.list.d/ros2.sources && ! -e /etc/apt/sources.list.d/ros2.list ]]; then
  say "2/5 ROS 2 paket kaynağı"
  version="$(curl -fsSL https://api.github.com/repos/ros-infrastructure/ros-apt-source/releases/latest | sed -n 's/.*"tag_name": *"\([^"]*\)".*/\1/p')"
  [[ -n "$version" ]] || fail "ROS paket kaynağının sürümü okunamadı. İnternet bağlantısını denetleyin."
  deb="$(mktemp --suffix=.deb)"
  curl -fsSL -o "$deb" "https://github.com/ros-infrastructure/ros-apt-source/releases/download/$version/ros2-apt-source_$version.${UBUNTU_CODENAME}_all.deb"
  sudo dpkg -i "$deb"
  rm -f "$deb"
fi

say "3/5 ROS 2 ve sürücüler"
sudo apt-get update
sudo apt-get install -y "${packages[@]}"
sudo usermod -aG dialout,video "$user"

say "4/5 Çalışma alanı"
set +u
# shellcheck disable=SC1091
source "$ros/setup.bash"
set -u
cd "$ws"
if ((pc)); then
  colcon build --symlink-install
else
  # Raspberry Pi'de aynı anda çok derleme belleği doldurabilir. Gazebo dünyası rover'da gerekmez
  colcon build --symlink-install --parallel-workers 2 --packages-skip igdir_gazebo
fi
set +u
# shellcheck disable=SC1091
source "$ws/install/setup.bash"
set -u
python3 -c 'from igdir.robot import config; config.create()'

if ((pc)); then
  say "Kurulum bitti"
  echo "  source $ws/install/setup.bash"
  echo "  ros2 launch igdir_bringup sim.launch.py"
  exit 0
fi

say "5/5 Açılış hizmeti"
sed -e "s|@KULLANICI@|$user|" -e "s|@WS@|$ws|" "$root/scripts/robot/igdir-rover.service" | sudo tee /etc/systemd/system/igdir-rover.service >/dev/null
sudo systemctl daemon-reload

say "Kurulum bitti"
echo "  Oturumu kapatıp açın: seri port ve kamera yetkisi yeni oturumda başlar."
echo "  Elle deneyin       : source $ws/install/setup.bash && ros2 launch igdir_bringup rover.launch.py"
echo "  Açılışa ekleyin    : sudo systemctl enable --now igdir-rover"
echo "  Günlüğü izleyin    : journalctl -fu igdir-rover"
