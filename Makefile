QCC ?= qcc
QXX ?= q++
CXX ?= c++
PYTHON ?= python3
QNX_ARCH ?= gcc_ntoaarch64le
QNX_CFLAGS ?= -O2 -Wall -Wextra -Werror
CXXFLAGS ?= -O2 -Wall -Wextra -Werror
CFLAGS ?= -O2 -Wall -Wextra -Werror
CAMERA_CPPFLAGS ?=
CAMERA_LDLIBS ?= -lcamapi

CONTROL_SOURCES := native/control.cpp native/sim_io.cpp native/perception.cpp native/lab.cpp
CONTROL_HEADERS := native/control.hpp native/perception.hpp

.PHONY: all test native host-native test-native test-ov5647 camera camera-plugin usb-mic bundle
all: native build/libpicar-qnx.so

native: build/picar-native

build/picar-transport.o: native/transport.c
	$(PYTHON) -c "from pathlib import Path; Path('build').mkdir(exist_ok=True)"
	$(QCC) -V$(QNX_ARCH) $(QNX_CFLAGS) -c -o $@ $<

build/picar-native: $(CONTROL_SOURCES) native/qnx_io.cpp $(CONTROL_HEADERS) build/picar-transport.o
	$(QXX) -V$(QNX_ARCH) -std=c++17 -D_QNX_SOURCE $(CXXFLAGS) -o $@ $(filter %.cpp %.o,$^)

host-native: build/picar-native-host

test-native: host-native build/test-native
	./build/test-native

test-ov5647: build/test-ov5647
	./build/test-ov5647

build/test-ov5647: tests/test_ov5647.c native/ov5647_sensor.c native/ov5647_sensor.h
	$(PYTHON) -c "from pathlib import Path; Path('build').mkdir(exist_ok=True)"
	$(CC) -std=c11 $(CFLAGS) -Inative -o $@ $(filter %.c,$^)

build/test-native: tests/test_native.cpp native/control.cpp native/control.hpp
	$(PYTHON) -c "from pathlib import Path; Path('build').mkdir(exist_ok=True)"
	$(CXX) -std=c++17 $(CXXFLAGS) -pthread -o $@ $(filter %.cpp,$^)

build/picar-native-host: $(CONTROL_SOURCES) $(CONTROL_HEADERS)
	$(PYTHON) -c "from pathlib import Path; Path('build').mkdir(exist_ok=True)"
	$(CXX) -std=c++17 $(CXXFLAGS) -pthread -o $@ $(filter %.cpp,$^)

build/libpicar-qnx.so: native/transport.c
	$(PYTHON) -c "from pathlib import Path; Path('build').mkdir(exist_ok=True)"
	$(QCC) -V$(QNX_ARCH) $(QNX_CFLAGS) -fPIC -shared -o $@ $<

camera: build/picar-snapshot

camera-plugin: build/libov5647_external_camera.so

build/ov5647_sensor.o: native/ov5647_sensor.c native/ov5647_sensor.h
	$(PYTHON) -c "from pathlib import Path; Path('build').mkdir(exist_ok=True)"
	$(QCC) -V$(QNX_ARCH) -std=c11 $(QNX_CFLAGS) -fPIC -c -o $@ $<

build/libov5647_external_camera.so: native/ov5647_camera.cpp native/ov5647_link.cpp native/ov5647_link.hpp native/ov5647_sensor.h build/ov5647_sensor.o
	$(QXX) -V$(QNX_ARCH) -std=c++17 -D_QNX_SOURCE $(CXXFLAGS) $(CAMERA_CPPFLAGS) -fPIC -shared -o $@ $(filter %.cpp %.o,$^)

build/picar-snapshot: native/snapshot.c
	$(PYTHON) -c "from pathlib import Path; Path('build').mkdir(exist_ok=True)"
	$(QCC) -V$(QNX_ARCH) $(QNX_CFLAGS) $(CAMERA_CPPFLAGS) -o $@ $< $(CAMERA_LDLIBS)

usb-mic: build/picar-usb-mic

build/picar-usb-mic: native/usb_mic.c
	$(PYTHON) -c "from pathlib import Path; Path('build').mkdir(exist_ok=True)"
	$(QCC) -V$(QNX_ARCH) $(QNX_CFLAGS) -o $@ $< -lusbdi

test:
	$(PYTHON) -m unittest discover -s tests -v

bundle: all
	$(PYTHON) scripts/bundle.py --controller build/picar-native --native build/libpicar-qnx.so
