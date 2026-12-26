"""Web sürümü: sunucunun kendisi ziyaretçinin tarayıcısında çalışır (Pyodide, WebAssembly).

Kod aynıdır. Bu paket yalnız tarayıcıda bulunmayan şeylerin karşılığını verir:

    shims      iş parçacığı, sanal paketler
    sockets    `websockets` paketinin yerine tarayıcının WebSocket nesnesi
    solids     `manifold3d` paketinin yerine aynı çekirdeğin JavaScript derlemesi
    store      SQLite veritabanının tarayıcıdaki kaydı
    host       FastAPI uygulamasını kapı açmadan çalıştırır
    app        sunucunun parçalarını birleştirir
    jobs       ağır hesapları öteki işçilere verir
    process    alt süreçlerin yerine geçen işçi
    system     Sistem sayfasının web sürümündeki bilgileri

JavaScript tarafı `frontend/src/web/`, derleme `frontend/web/` klasöründedir.
"""
