/// Sanal kart: iki ESP32'nin yazılımını ve basit bir rover fiziğini bilgisayarda gerçek zamanlı çalıştırır.
/// Donanım yokken `bench.py`, ROS düğümleri ve platform gerçek seri porttaymış gibi denenir.
///
///   python3 scripts/robot/sanal_kart.py            derler ve çalıştırır
///   python3 scripts/robot/bench.py --sanal durum
///
/// Klasörde üç seri port açılır: `sol`, `sag` ve sağ karttaki telsizin havadaki öbür ucu `telsiz`.
/// Standart girişten yazılan komutlar arıza ve ortam değiştirir, `yardim` listeler.
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <stdlib.h>
#include <sys/stat.h>
#include <termios.h>
#include <unistd.h>

#include <chrono>
#include <ctime>
#include <iostream>
#include <sstream>
#include <thread>

#include "model.h"

namespace {

volatile sig_atomic_t quit = 0;

struct Port {
  int master = -1, slave = -1;
  std::string link;

  bool open(const std::string& path) {
    master = posix_openpt(O_RDWR | O_NOCTTY | O_NONBLOCK);
    if (master < 0 || grantpt(master) || unlockpt(master)) return false;
    const char* name = ptsname(master);
    if (!name) return false;
    // Uç açık tutulur; yoksa karşı program kapanınca hat kopmuş sayılır
    slave = ::open(name, O_RDWR | O_NOCTTY);
    termios t{};
    tcgetattr(slave, &t);
    cfmakeraw(&t);
    tcsetattr(slave, TCSANOW, &t);
    link = path;
    unlink(link.c_str());
    return symlink(name, link.c_str()) == 0;
  }
  void write(const uint8_t* d, size_t n) const {
    // Okuyan yoksa tampon dolar, veri gerçek karttaki gibi atılır
    if (::write(master, d, n) < 0) return;
  }
  template <class F>
  void read(F&& use) const {
    uint8_t buf[512];
    for (ssize_t n; (n = ::read(master, buf, sizeof(buf))) > 0;) use(buf, static_cast<size_t>(n));
  }
  void close() const {
    if (!link.empty()) unlink(link.c_str());
  }
};

std::string nmea(const std::string& body) {
  uint8_t sum = 0;
  for (char c : body) sum ^= static_cast<uint8_t>(c);
  char end[8];
  std::snprintf(end, sizeof(end), "*%02X\r\n", sum);
  return "$" + body + end;
}

/// Rover'ın x-y konumunu alıcının göndereceği RMC ve GGA satırlarına çevirir
std::string fix(const sim::Physics& p, double lat0, double lon0) {
  const double lat = lat0 + p.y / 111320, lon = lon0 + p.x / (111320 * std::cos(lat0 / 57.29578));
  const auto dm = [](double deg, int width) {
    char s[24];
    std::snprintf(s, sizeof(s), "%0*d%08.5f", width, static_cast<int>(deg), (deg - static_cast<int>(deg)) * 60);
    return std::string(s);
  };
  const std::time_t now = std::time(nullptr);
  std::tm t{};
  gmtime_r(&now, &t);
  char rmc[120], gga[120];
  const double course = std::fmod(450 - p.yaw * 57.29578, 360);
  std::snprintf(rmc, sizeof(rmc), "GPRMC,%02d%02d%02d.00,A,%s,N,%s,E,%.2f,%.1f,%02d%02d%02d,,,A", t.tm_hour, t.tm_min, t.tm_sec, dm(lat, 2).c_str(), dm(lon, 3).c_str(),
                std::fabs(p.v) * 1.94384, course < 0 ? course + 360 : course, t.tm_mday, t.tm_mon + 1, t.tm_year % 100);
  std::snprintf(gga, sizeof(gga), "GPGGA,%02d%02d%02d.00,%s,N,%s,E,1,08,1.0,850.0,M,20.0,M,,", t.tm_hour, t.tm_min, t.tm_sec, dm(lat, 2).c_str(), dm(lon, 3).c_str());
  return nmea(rmc) + nmea(gga);
}

constexpr char HELP[] =
    "dugme 0|1                 acil durdurma düğmesi\n"
    "mesafe sol|sag 0|1 m      ultrasonik ölçümü, 0 yankı yok\n"
    "gerilim V                 bataryanın yüksüz gerilimi\n"
    "yuk A                     motor dışı akım\n"
    "egim derece               zemin eğimi, artı yokuş yukarı\n"
    "kaldir 0|1                tekerler boşta\n"
    "sikistir sol|sag 0-2 Nm   teker sıkışması\n"
    "ters sol|sag 0-2 0|1      motor uçları yer değiştirmiş\n"
    "kopuk sol|sag 0-2 0|1     enkoder kablosu kopuk\n"
    "imu 0|1, gnss 0|1         aygıtı çıkarır ya da takar\n"
    "konum                     gerçek konumu yazar\n"
    "cik                       kapatır\n";

}  // namespace

int main(int argc, char** argv) {
  std::string dir = "/tmp/igdir-sanal";
  double lat = 39.9237, lon = 44.045;
  for (int i = 1; i + 1 < argc; i += 2) {
    const std::string k = argv[i];
    if (k == "--dizin") dir = argv[i + 1];
    if (k == "--enlem") lat = std::atof(argv[i + 1]);
    if (k == "--boylam") lon = std::atof(argv[i + 1]);
  }
  mkdir(dir.c_str(), 0755);
  signal(SIGINT, [](int) { quit = 1; });
  signal(SIGTERM, [](int) { quit = 1; });
  signal(SIGPIPE, SIG_IGN);

  Port port[2], air;
  if (!port[0].open(dir + "/sol") || !port[1].open(dir + "/sag") || !air.open(dir + "/telsiz")) {
    std::perror("sanal port açılamadı");
    return 1;
  }
  sim::Rover rover;
  for (int s = 0; s < 2; ++s) {
    rover.hal[s].store = dir + (s ? "/sag.ayar" : "/sol.ayar");
    rover.hal[s].to_host = [&, s](const uint8_t* d, size_t n) { port[s].write(d, n); };
  }
  rover.hal[1].to_radio = [&](const uint8_t* d, size_t n) { air.write(d, n); };
  rover.begin();
  std::cout << "hazir " << dir << std::endl;

  using clock = std::chrono::steady_clock;
  auto next = clock::now();
  bool gnss = true, input = true;
  std::string line;
  sim::Physics& p = rover.physics;

  const auto command = [&](const std::string& text) {
    std::istringstream in(text);
    std::string k, side;
    in >> k;
    const auto where = [&] { return in >> side ? side == "sag" ? 1 : 0 : 0; };
    if (k == "dugme") in >> rover.hal[0].pressed;
    else if (k == "gerilim") in >> p.soc_v;
    else if (k == "yuk") in >> p.load_a;
    else if (k == "egim") { double d = 0; in >> d; p.slope = d / 57.29578; }
    else if (k == "kaldir") in >> p.lifted;
    else if (k == "imu") { bool on = true; in >> on; rover.hal[1].bus.present[0x28] = on; }
    else if (k == "gnss") in >> gnss;
    else if (k == "mesafe") { const int s = where(); int i = 0; double m = 0; in >> i >> m; rover.hal[s].range[i & 1] = m; }
    else if (k == "sikistir") { const int s = where(); int i = 0; double nm = 0; in >> i >> nm; p.jam[s][i % 3] = nm; }
    else if (k == "ters") { const int s = where(); int i = 0; bool on = true; in >> i >> on; rover.hal[s].swapped[i % 3] = on; }
    else if (k == "kopuk") { const int s = where(); int i = 0; bool on = true; in >> i >> on; rover.hal[s].broken[i % 3] = on; }
    else if (k == "cik") quit = 1;
    else if (k == "konum") {
      char s[200];
      std::snprintf(s, sizeof(s), R"({"x": %.4f, "y": %.4f, "yaw": %.4f, "v": %.4f, "w": %.4f, "volt": %.3f, "amper": %.3f})", p.x, p.y, p.yaw, p.v, p.w, p.bus_v, p.bus_a);
      std::cout << s << std::endl;
      return;
    } else std::cout << HELP;
    std::cout << "tamam" << std::endl;
  };

  for (long k = 0; !quit; ++k) {
    for (int s = 0; s < 2; ++s) port[s].read([&](const uint8_t* d, size_t n) { rover.board[s].onHost(d, n); });
    air.read([&](const uint8_t* d, size_t n) { rover.board[1].onRadio(d, n); });
    if (gnss && k % 100 == 50) {
      const std::string text = fix(p, lat, lon);
      rover.board[0].onGnss(reinterpret_cast<const uint8_t*>(text.data()), text.size());
    }
    rover.tick();
    pollfd in{0, POLLIN, 0};
    while (input && poll(&in, 1, 0) > 0) {
      char c;
      if (::read(0, &c, 1) != 1) {
        input = false;  // giriş kapandı: hizmet olarak çalışmayı sürdürür
        break;
      }
      if (c == '\n') command(line), line.clear();
      else line += c;
    }
    next += std::chrono::milliseconds(10);
    // Bilgisayar uyuduysa geçen süre bir anda işlenmez
    if (clock::now() - next > std::chrono::milliseconds(200)) next = clock::now();
    std::this_thread::sleep_until(next);
  }
  for (const Port& q : {port[0], port[1], air}) q.close();
  return 0;
}
