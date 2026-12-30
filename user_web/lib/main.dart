import 'dart:async';
import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:latlong2/latlong.dart';
import 'package:pointer_interceptor/pointer_interceptor.dart';

import 'data.dart';
import 'parking_comparison.dart';
import 'parking_cars.dart';
import 'subway_preview.dart';
import 'traffic.dart';
import 'traffic_snapshot.dart';
import 'schematic.dart';
import 'forecast.dart';
import 'google_map.dart';

void main() => runApp(
  MaterialApp(
    debugShowCheckedModeBanner: false,
    title: '서울 이동 예측',
    theme: ThemeData(
      fontFamily: "SeoulSans",
      colorScheme: ColorScheme.fromSeed(seedColor: blue, primary: blue),
      scaffoldBackgroundColor: const Color(0xfff1f5f9),
      useMaterial3: true,
    ),
    home: const Home(),
  ),
);

class Home extends StatefulWidget {
  const Home({super.key});
  @override
  State<Home> createState() => _HomeState();
}

class _HomeState extends State<Home> with SingleTickerProviderStateMixin {
  late final AnimationController shortcutController = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 250),
  );
  final map = MapController();
  List<Road> roads = [];
  final snapshot = TrafficSnapshot();
  Map<String, num?> get values => snapshot.values;
  Map<String, String> get status => snapshot.status;
  bool active = false;
  Timer? timer;
  int selected = -1;
  bool zoomed = false;
  final google = GoogleMapController();
  bool parkingMode = false;
  bool subwayMode = false;
  final subway = SubwayPreview();
  Timer? subwayTimer;

  void toggleSubway() {
    final enable = !subwayMode;
    subwayTimer?.cancel();
    setState(() {
      parkingMode = false;
      subwayMode = enable;
      forecastHour = enable ? 1 : 0;
    });
    if (enable) {
      refreshSubway();
      subwayTimer = Timer.periodic(const Duration(minutes: 1), (_) => refreshSubway());
    }
  }

  Future<void> refreshSubway() async {
    await subway.refresh(() {
      if (mounted && subwayMode) setState(() {});
    });
  }

  bool subwayMarker(int i) => subwayMode && (i == 0 || i == 1 || i == 4 || i == 5);
  bool gangnamSplit = false;
  double gangnamZoom = 11;
  bool splitGangnam(double zoom) {
    // Web Mercator vertical pixel separation at Gangnam latitude.
    final gap = 0.00165 * 256 * (1 << zoom.floor()) / (360 * .793);
    return zoom >= 15 && gap >= (subwayMode ? (gangnamSplit ? 110 : 126) : (gangnamSplit ? 48 : 64));
  }
  void updateGangnamZoom(double zoom) {
    gangnamZoom = zoom;
    final split = splitGangnam(zoom);
    if (split != gangnamSplit) setState(() => gangnamSplit = split);
  }
  bool get separateGangnam => splitGangnam(gangnamZoom);
  bool comparisonFolded = false;
  int forecastHour = 0;
  final parking = ParkingComparisonData();
  final parkingCars = ParkingCars();
  Timer? parkingTimer;

  void toggleParking() {
    subwayTimer?.cancel();
    setState(() {
      subwayMode = false;
      parkingMode = !parkingMode;
      comparisonFolded = false;
      forecastHour = 0;
    });
    if (parkingMode) refreshParking();
  }

  Future<void> refreshParking() async {
    if (!mounted || !parkingPageVisible) return;
    await parking.refresh(() {
      if (mounted) setState(() {});
    }, includeForecasts: parkingMode);
  }

  List<Map<String, dynamic>> get carLayouts => parkingCars.layouts(
    parking, parkingMode ? forecastHour : 0);

  String parkingLabel(int i) => parking.label(i == 2 ? 1 : 3, forecastHour);
  String provider = 'schematic';
  String mapType = 'roadmap';
  String googleKey = '';
  bool tileError = false;
  int mapSelection = 0;

  void selectProvider(String value) {
    if (!const ['roadmap', 'satellite', 'hybrid'].contains(value)) return;
    setState(() => mapType = value);
    if (provider != 'google') {
      unawaited(loadMapsConfig(++mapSelection, explicit: true));
    }
  }

  Future<void> loadMapsConfig(int selection, {bool explicit = false}) async {
    String key = '';
    try {
      final config = await request('/api/config/maps')
          .timeout(const Duration(seconds: 8));
      final value = config['browserKey'];
      if (value is String) key = value.trim();
    } catch (_) {
      // Keep the schematic map available while the backend is offline.
    }
    if (!mounted || selection != mapSelection) return;
    setState(() {
      googleKey = key;
      provider = key.isEmpty ? 'schematic' : 'google';
      tileError = explicit && key.isEmpty;
    });
  }

  void moveTo(LatLng p, double z) {
    if (provider == 'google') {
      google.move(p, z);
    } else {
      map.move(p, z);
    }
  }

  void fitPoints(List<LatLng> pts, CameraFit fallback) {
    if (provider == 'google') {
      google.fit(pts);
    } else {
      map.fitCamera(fallback);
    }
  }

  @override
  void initState() {
    super.initState();
    unawaited(refreshParking());
    parkingTimer = Timer.periodic(const Duration(minutes: 1), (_) => refreshParking());
    unawaited(loadMapsConfig(mapSelection));
    rootBundle.loadString('assets/geo.json').then((s) {
      if (!mounted) return;
      setState(
        () => roads = [for (final f in jsonDecode(s)['features']) Road(f)],
      );
      refresh();
      timer = Timer.periodic(const Duration(seconds: 60), (_) => refresh());
    });
  }

  @override
  void dispose() {
    subwayTimer?.cancel();
    parkingTimer?.cancel();
    shortcutController.dispose();
    timer?.cancel();
    map.dispose();
    super.dispose();
  }

  void settleShortcuts(bool expanded) {
    shortcutController.animateTo(
      expanded ? 1.0 : 0.0,
      curve: Curves.easeOutCubic,
    );
  }

  Future<void> refresh() async {
    if (!mounted || active) return;
    setState(() => active = true);
    try {
      final response = await request('/api/traffic/latest');
      if (!mounted) return;
      snapshot.apply(response, roads);
    } catch (e) {
      if (!mounted) return;
      debugPrint('Traffic ($base): $e');
      for (final group in status.keys.toList()) {
        snapshot.failed(group, '연결 확인');
      }
    } finally {
      if (mounted) setState(() => active = false);
    }
  }

  CameraFit fit(bool small) => CameraFit.coordinates(
    coordinates: [
      ...points,
      const LatLng(37.546, 126.902),
      const LatLng(37.516, 127.033),
    ],
    padding: EdgeInsets.fromLTRB(
      small ? 38 : 96,
      small ? 100 : 65,
      small ? 38 : 210,
      small ? 90 : 76,
    ),
  );
  Future<void> open(int i) async {
    final p = i == 4 ? 0 : i;
    void focus(int line) {
      final index = p == 0 && line == 1 ? 4 : p;
      setState(() => selected = index);
      moveTo(points[index], 15);
    }

    focus(i == 4 ? 1 : 0);
    google.interactive(false);
    try {
      await showDialog(
        context: context,
        builder: (_) => Forecast(p, i == 4 ? 1 : 0, focus),
      );
    } finally {
      google.interactive(true);
    }
    if (mounted) setState(() => selected = -1);
  }

  Widget marker(int i, bool compact) {
    if (i == 5 && !subwayMode) {
      return Center(child: GestureDetector(onTap: () => open(0), child: Container(
        width: 48, height: 40, alignment: Alignment.center,
        decoration: BoxDecoration(color: selected == 0 || selected == 4 ? blue : ink,
          shape: BoxShape.circle, border: Border.all(color: Color(colors[0]), width: 3)),
        child: const Text('강남역', style: TextStyle(color: Colors.white, fontSize: 11, fontWeight: FontWeight.bold)))));
    }
    if (subwayMarker(i)) {
      return Stack(clipBehavior: Clip.none, children: [
        Align(alignment: Alignment.center, child: GestureDetector(
          onTap: () => open(i == 5 ? 0 : i), child: Container(
            width: 54, height: 44, alignment: Alignment.center,
            decoration: BoxDecoration(color: selected == i || (i == 5 && (selected == 0 || selected == 4)) ? blue : ink,
              shape: BoxShape.circle, border: Border.all(color: Color(colors[i == 5 ? 0 : i]), width: 3)),
            child: Text(i == 5 ? '강남역' : i == 0 ? '강남 2' : i == 1 ? '여의도' : '신분당',
              style: const TextStyle(color: Colors.white, fontSize: 11, fontWeight: FontWeight.bold)),
          ),
        )),
        Positioned(left: 188, top: 0, child: GestureDetector(onTap: () => open(i == 5 ? 0 : i),
          child: SubwayBubble(label: subway.label(i, forecastHour)),
        )),
      ]);
    }
    if (i == 2 || i == 3) {
      return Stack(clipBehavior: Clip.none, children: [
        Align(alignment: Alignment.bottomCenter, child: GestureDetector(
          behavior: HitTestBehavior.opaque, onTap: () => open(i),
          child: SizedBox(width: 44, height: 56, child: CustomPaint(
            painter: ParkingPinPainter(selected == i ? const Color(0xff1d4ed8) : blue),
            child: Align(alignment: const Alignment(0, -.28), child: Text(
              i == 2 ? 'P1' : 'P3', style: const TextStyle(color: Colors.white,
                fontSize: 12, fontWeight: FontWeight.bold))),
          )),
        )),
        if (parkingMode) Positioned(left: 99, top: 11, child: GestureDetector(
          onTap: () => open(i), child: Material(color: Colors.white, elevation: 2,
            shape: StadiumBorder(side: const BorderSide(color: blue)),
            child: Padding(padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 4),
              child: Text(parkingLabel(i), style: const TextStyle(fontSize: 11,
                fontWeight: FontWeight.bold))))),
        ),
      ]);
    }
    final c = Color(colors[i]);
    final text = [
      '강남역 (2호선)',
      '여의도역 (5·9호선)',
      '여의도 1주차장',
      '여의도 3주차장',
      '강남역 (신분당선)',
    ][i];
    return Center(
      child: Tooltip(
        message: text,
        child: Material(
          color: selected == i ? blue : ink,
          elevation: 5,
          shape: StadiumBorder(side: BorderSide(color: c, width: 2.5)),
          child: InkWell(
            borderRadius: BorderRadius.circular(40),
            onTap: () => open(i),
            child: Padding(
              padding: EdgeInsets.symmetric(
                horizontal: compact ? 7 : 12,
                vertical: 7,
              ),
              child: Text(
                compact ? ['강남 2', '여의도', 'P1', 'P3', '신분당'][i] : text,
                style: const TextStyle(
                  fontSize: 12,
                  color: Colors.white,
                  fontWeight: FontWeight.bold,
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }

  Future<void> details() async {
    google.interactive(false);
    try {
      await showModalBottomSheet(
        context: context,
        showDragHandle: true,
        isScrollControlled: true,
        builder: (ctx) => SafeArea(
          child: ConstrainedBox(
            constraints: BoxConstraints(
              maxHeight: MediaQuery.sizeOf(ctx).height * .72,
            ),
            child: ListView(
              shrinkWrap: true,
              padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
              children: [
                const Text(
                  '방향별 교통량',
                  style: TextStyle(fontSize: 20, fontWeight: FontWeight.bold),
                ),
                const Text(
                  '시간당 1,000대 미만 · 2,500대 미만 · 2,500대 이상\n구간을 선택하면 확대됩니다. 회색은 자료 없음입니다.\n저장된 교통량이며 실측·보정 여부는 구분되지 않습니다.',
                ),
                for (final r in roads)
                  ListTile(
                    contentPadding: EdgeInsets.zero,
                    title: Text(
                      '${r.id}   ${r.info["name"]}  ·  ${status[r.group]}',
                    ),
                    subtitle: Column(
                      children: [
                        for (final d in r.dirs)
                          Builder(
                            builder: (_) {
                              final v = values['${r.id}_$d'];
                              return Row(
                                children: [
                                  Icon(Icons.circle, size: 10, color: level(v)),
                                  Expanded(
                                    child: Text(
                                      '  $d  ${r.label(d)}',
                                      style: const TextStyle(fontSize: 12),
                                    ),
                                  ),
                                  Text(v == null ? '자료 없음' : '${fmt(v)}대/시'),
                                ],
                              );
                            },
                          ),
                      ],
                    ),
                    onTap: () {
                      Navigator.pop(ctx);
                      fitPoints(
                        r.path,
                        CameraFit.coordinates(
                          coordinates: r.path,
                          padding: const EdgeInsets.symmetric(
                            horizontal: 68,
                            vertical: 142,
                          ),
                          maxZoom: 16,
                        ),
                      );
                    },
                  ),
              ],
            ),
          ),
        ),
      );
    } finally {
      google.interactive(true);
    }
  }

  @override
  Widget build(BuildContext context) {
    final size = MediaQuery.sizeOf(context);
    final small = size.width < 720 || size.height < 510;
    final tiny = size.width < 420;
    final compact = !zoomed;
    final shortcutWidth = (size.width - 24).clamp(0.0, 155.0).toDouble();
    final safe = MediaQuery.paddingOf(context);
    final dialBelow = size.width < 1050;
    final toolbar = size.width < 600 ? 76.0 : 56.0;
    final dialHeight = (parkingMode || subwayMode) && dialBelow ? 60.0 : 0.0;
    final shortcutHeight = (size.height - safe.vertical - toolbar - dialHeight - 12)
        .clamp(0.0, 264.0).toDouble();
    Widget panel(Widget child) => PointerInterceptor(
      child: Material(
        elevation: 4,
        color: Colors.white,
        borderRadius: BorderRadius.circular(12),
        clipBehavior: Clip.antiAlias,
        child: child,
      ),
    );
    Widget nav(int i) => SizedBox(
      width: shortcutWidth,
      height: 56,
      child: Material(
        elevation: 3,
        color: selected == i ? blue : Colors.white,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(10),
          side: const BorderSide(color: ink, width: 1.5),
        ),
        clipBehavior: Clip.antiAlias,
        child: InkWell(
          onTap: () {
            settleShortcuts(false);
            open(i);
          },
          hoverColor: const Color(0xffdbeafe),
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 4, vertical: 6),
            child: FittedBox(
              fit: BoxFit.scaleDown,
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Text(names[i], style: TextStyle(
                    fontSize: 14, fontWeight: FontWeight.bold,
                    color: selected == i ? Colors.white : ink,
                  )),
                  Text(subs[i], style: TextStyle(
                    fontSize: 11,
                    color: selected == i ? Colors.white : ink,
                  )),
                ],
              ),
            ),
          ),
        ),
      ),
    );
    void zoom(int n) {
      if (provider == 'google') {
        google.zoom(n);
      } else {
        map.move(map.camera.center, (map.camera.zoom + n).clamp(9, 18));
      }
    }

    return Scaffold(
      appBar: AppBar(
        bottom: dialHeight == 0 ? null : PreferredSize(
          preferredSize: Size.fromHeight(dialHeight),
          child: SizedBox(height: dialHeight, child: ParkingTimeDial(
            key: ValueKey(subwayMode), minHour: subwayMode ? 1 : 0, maxHour: subwayMode ? 48 : 6,
            hour: forecastHour, onChanged: (h) => setState(() => forecastHour = h),
          )),
        ),
        backgroundColor: Colors.white,
        foregroundColor: ink,
        surfaceTintColor: Colors.transparent,
        elevation: 2,
        toolbarHeight: size.width < 600 ? 76 : 56,
        titleSpacing: size.width < 600 ? 8 : 12,
        title: LayoutBuilder(
          builder: (context, constraints) {
            final narrow = constraints.maxWidth < 390;
            final title = Text(
              narrow ? '지하철 승하차 ·\n한강공원 주차 예측' : '지하철 승하차 · 한강공원 주차 예측',
              textAlign: TextAlign.start,
              style: TextStyle(fontSize: narrow ? 13 : 16, fontWeight: FontWeight.bold, height: 1.15),
            );
            final mapMenu = PopupMenuButton<String>(
              tooltip: '지도 유형 선택',
              initialValue: mapType,
              onSelected: selectProvider,
              itemBuilder: (_) => const [
                PopupMenuItem(value: 'roadmap', child: Text('일반 지도')),
                PopupMenuItem(value: 'satellite', child: Text('위성 지도')),
                PopupMenuItem(value: 'hybrid', child: Text('혼합 지도')),
              ],
              child: Padding(
                padding: EdgeInsets.symmetric(horizontal: narrow ? 2 : 8, vertical: narrow ? 6 : 12),
                child: Text(
                  provider != 'google' ? '지도 연결 ▾' :
                      mapType == 'satellite' ? '위성 지도 ▾' :
                      mapType == 'hybrid' ? '혼합 지도 ▾' : '일반 지도 ▾',
                  style: TextStyle(fontSize: narrow ? 11 : 12, color: blue),
                ),
              ),
            );
            if (narrow) {
              return Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  FittedBox(fit: BoxFit.scaleDown, alignment: Alignment.centerLeft, child: title),
                  mapMenu,
                ],
              );
            }
            return Row(
              children: [
                const Icon(Icons.directions_car, color: blue),
                const SizedBox(width: 8),
                Flexible(child: FittedBox(fit: BoxFit.scaleDown, alignment: Alignment.centerLeft, child: title)),
                mapMenu,
              ],
            );
          },
        ),
        actions: [
          if ((parkingMode || subwayMode) && !dialBelow)
            SizedBox(width: 390, child: ParkingTimeDial(
              key: ValueKey(subwayMode), minHour: subwayMode ? 1 : 0, maxHour: subwayMode ? 48 : 6,
            hour: forecastHour, onChanged: (h) => setState(() => forecastHour = h),
            )),
          GestureDetector(
            behavior: HitTestBehavior.opaque,
            onVerticalDragStart: (_) => shortcutController.stop(),
            onVerticalDragUpdate: (d) {
              if (shortcutHeight > 0) {
                shortcutController.value = (shortcutController.value +
                    (d.primaryDelta ?? 0) / shortcutHeight).clamp(0.0, 1.0).toDouble();
              }
            },
            onVerticalDragEnd: (d) {
              final speed = d.primaryVelocity ?? 0;
              settleShortcuts(speed.abs() > 350 ? speed > 0 : shortcutController.value >= .5);
            },
            onVerticalDragCancel: () => settleShortcuts(shortcutController.value >= .5),
            child: AnimatedBuilder(
              animation: shortcutController,
              builder: (_, __) => TextButton.icon(
                label: Text(
                  size.width < 600 ? '지점\n바로가기' : '지점 바로가기',
                  textAlign: TextAlign.center,
                  style: TextStyle(fontSize: size.width < 600 ? 11 : 12, height: 1.2),
                ),
                style: TextButton.styleFrom(
                  foregroundColor: ink,
                  padding: EdgeInsets.symmetric(horizontal: size.width < 600 ? 4 : 8),
                ),
                iconAlignment: IconAlignment.end,
                onPressed: () => settleShortcuts(shortcutController.value < .5),
                icon: Transform.rotate(
                  angle: 3.141592653589793 * shortcutController.value,
                  child: const Icon(Icons.keyboard_arrow_down),
                ),
              ),
            ),
          ),
          const SizedBox(width: 8),
        ],
      ),
      body: SafeArea(
        top: false,
        child: Stack(
          children: [
            if (provider == 'google')
              GoogleMapView(
                browserKey: googleKey,
                mapType: mapType,
                controller: google,
                roads: roads,
                values: values,
                selected: selected,
                parkingCars: carLayouts,
                parkingLabels: parkingMode ? {'2': parkingLabel(2), '3': parkingLabel(3)} :
                    subwayMode ? {for (final i in [0, 1, 4, 5]) '$i': subway.label(i, forecastHour)} : const {},
                onTap: (i) {
                  open(i);
                },
                onError: () {
                  if (mounted && provider == 'google') {
                    setState(() {
                      provider = 'schematic';
                      tileError = true;
                    });
                  }
                },
              )
            else
              FlutterMap(
                mapController: map,
                options: MapOptions(
                  initialCenter: const LatLng(37.52, 126.966),
                  initialZoom: 11,
                  initialCameraFit: fit(small),
                  minZoom: 9,
                  maxZoom: 18,
                  interactionOptions: const InteractionOptions(
                    flags: InteractiveFlag.all & ~InteractiveFlag.rotate,
                  ),
                  onPositionChanged: (camera, _) {
                    updateGangnamZoom(camera.zoom);
                    if ((camera.zoom >= 13) != zoomed)
                      setState(() => zoomed = camera.zoom >= 13);
                  },
                ),
                children: [
                  const Schematic(),
                  Traffic(roads, values),
                  ParkingCarsLayer(layouts: carLayouts),
                  MarkerLayer(
                    markers: [
                      for (int i = 0; i < 6; i++)
                        if (i == 5 ? !separateGangnam : (i != 0 && i != 4) || separateGangnam)
                        Marker(
                          point: i == 5 ? const LatLng(37.497125, 127.028025) : points[i],
                          width: subwayMarker(i) ? 320 : (i == 2 || i == 3) ? 150 : (compact ? 80 : 160),
                          height: subwayMarker(i) ? (i == 1 || i == 5 ? 132 : 80) : (i == 2 || i == 3) ? 56 : 40,
                          alignment: subwayMarker(i) || i == 5 ? Alignment.center : (i == 2 || i == 3) ? Alignment.bottomCenter : [
                            Alignment.topCenter,
                            Alignment.bottomCenter,
                            Alignment.centerRight,
                            Alignment.topCenter,
                            Alignment.bottomCenter,
                          ][i],
                          child: marker(i, compact),
                        ),
                    ],
                  ),
                ],
              ),
            Positioned(top: 8, left: 8, child: panel(Row(
              mainAxisSize: MainAxisSize.min, children: [
                TextButton.icon(onPressed: toggleParking,
                  style: TextButton.styleFrom(backgroundColor: parkingMode ? blue : Colors.white,
                    foregroundColor: parkingMode ? Colors.white : ink),
                  icon: const Icon(Icons.local_parking), label: const Text('주차장')),
                TextButton.icon(onPressed: toggleSubway,
                  style: TextButton.styleFrom(backgroundColor: subwayMode ? blue : Colors.white,
                    foregroundColor: subwayMode ? Colors.white : ink),
                  icon: const Icon(Icons.train), label: const Text('지하철')),
              ],
            ))),
            if (parkingMode)
              Positioned(
                left: 8,
                right: small ? 8 : null,
                top: small ? null : 62,
                bottom: small ? 112 : null,
                width: small ? null : 320,
                child: panel(ConstrainedBox(
                  constraints: BoxConstraints(maxHeight: (size.height * (small ? .40 : .65)).clamp(80.0, 550.0).toDouble()),
                  child: ParkingComparisonPanel(data: parking, hour: forecastHour,
                    folded: comparisonFolded, onFold: () => setState(() => comparisonFolded = !comparisonFolded),
                    onClose: toggleParking, onDetail: (lot) => open(lot == 1 ? 2 : 3)),
                )),
              ),
            Positioned(
              top: 0,
              right: 12,
              width: shortcutWidth,
              child: AnimatedBuilder(
                animation: shortcutController,
                builder: (_, __) {
                  final visible = shortcutHeight * shortcutController.value;
                  if (visible <= 0 || shortcutWidth <= 0) {
                    return const SizedBox.shrink();
                  }
                  return PointerInterceptor(
                    child: SizedBox(
                      width: shortcutWidth,
                      height: visible,
                      child: ClipRect(
                        child: OverflowBox(
                          alignment: Alignment.topCenter,
                          minHeight: shortcutHeight,
                          maxHeight: shortcutHeight,
                          child: ListView(
                            padding: const EdgeInsets.symmetric(vertical: 8),
                            children: [
                              for (int i = 0; i < 4; i++) ...[
                                if (i > 0) const SizedBox(height: 8),
                                nav(i),
                              ],
                            ],
                          ),
                        ),
                      ),
                    ),
                  );
                },
              ),
            ),
            if (tileError)
              Positioned(
                top: 8,
                left: 10,
                right: small ? 10 : 190,
                child: panel(
                  Padding(
                    padding: const EdgeInsets.all(8),
                    child: Wrap(
                      crossAxisAlignment: WrapCrossAlignment.center,
                      children: [
                        Text(
                          googleKey.isEmpty
                              ? '지도 설정을 가져오지 못했습니다. 서버 연결과 브라우저 키를 확인하세요.'
                              : 'Google Maps 로딩 실패 · API 활성화, 결제, 키 제한 및 네트워크 확인',
                        ),
                        TextButton(
                          onPressed: () => setState(() => tileError = false),
                          child: const Text('닫기'),
                        ),
                      ],
                    ),
                  ),
                ),
              ),
            Positioned(
              bottom: 45,
              right: 12,
              child: panel(
                Column(
                  children: [
                    IconButton(
                      tooltip: '전체 보기',
                      onPressed: () => fitPoints([
                        ...points,
                        const LatLng(37.546, 126.902),
                        const LatLng(37.516, 127.033),
                      ], fit(small)),
                      icon: const Icon(Icons.center_focus_strong),
                    ),
                    IconButton(
                      tooltip: '확대',
                      onPressed: () => zoom(1),
                      icon: const Icon(Icons.add),
                    ),
                    IconButton(
                      tooltip: '축소',
                      onPressed: () => zoom(-1),
                      icon: const Icon(Icons.remove),
                    ),
                  ],
                ),
              ),
            ),
            Positioned(
              bottom: 45,
              left: 10,
              child: ConstrainedBox(
                constraints: BoxConstraints(maxWidth: size.width - 84),
                child: panel(
                  Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Flexible(
                        child: InkWell(
                          onTap: details,
                          child: Padding(
                            padding: const EdgeInsets.all(10),
                            child: FittedBox(
                              fit: BoxFit.scaleDown,
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Row(
                                    children: [
                                      const Text(
                                        '교통량  ',
                                        style: TextStyle(
                                          fontWeight: FontWeight.bold,
                                        ),
                                      ),
                                      for (int i = 0; i < 3; i++) ...[
                                        Icon(
                                          Icons.circle,
                                          size: 10,
                                          color: levels[i],
                                        ),
                                        Text(
                                          ' ${["적음", "보통", "많음"][i]}  ',
                                          style: const TextStyle(fontSize: 12),
                                        ),
                                      ],
                                      const Icon(Icons.expand_less, size: 17),
                                    ],
                                  ),
                                  Text(
                                    '여의도 ${status["yeouido"]}  ·  강남 ${status["gangnam"]}',
                                    style: const TextStyle(fontSize: 11),
                                  ),
                                  if (!tiny)
                                    const Text(
                                      '구간 보기  ·  확대하면 차량 흐름 표시',
                                      style: TextStyle(
                                        fontSize: 11,
                                        color: blue,
                                      ),
                                    ),
                                ],
                              ),
                            ),
                          ),
                        ),
                      ),
                      IconButton(
                        tooltip: '교통량 갱신',
                        onPressed: !active ? refresh : null,
                        icon: !active
                            ? const Icon(Icons.refresh)
                            : const SizedBox.square(
                                dimension: 16,
                                child: CircularProgressIndicator(
                                  strokeWidth: 2,
                                ),
                              ),
                      ),
                    ],
                  ),
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
