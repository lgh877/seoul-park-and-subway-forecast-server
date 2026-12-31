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
import 'look.dart';
import 'night_sky.dart';
import 'overview.dart';
import 'map_design.dart';

void main() => runApp(const App());

/// Night from sunset to sunrise in Seoul, unless the reader picked one.
class App extends StatefulWidget {
  const App({super.key});
  @override
  State<App> createState() => _AppState();
}

class _AppState extends State<App> {
  // ?night=1 or ?night=0 in the address fixes the screen, for showing it to others.
  bool? choice = switch (Uri.base.queryParameters['night']) { '1' => true, '0' => false, _ => null };
  late bool auto = isNight(koreaNow());
  late final Timer timer;
  @override
  void initState() {
    super.initState();
    timer = Timer.periodic(const Duration(seconds: 30), (_) {
      final now = isNight(koreaNow());
      if (now != auto) setState(() => auto = now);
    });
  }
  @override
  void dispose() { timer.cancel(); super.dispose(); }
  @override
  Widget build(BuildContext context) => MaterialApp(
    debugShowCheckedModeBanner: false,
    title: '서울 이동 예측',
    theme: (choice ?? auto) ? Look.dark.theme : Look.day.theme,
    home: Home(automatic: choice == null, onNight: (v) => setState(() => choice = v)),
  );
}

class Home extends StatefulWidget {
  final bool automatic;
  final ValueChanged<bool?> onNight;
  const Home({super.key, required this.automatic, required this.onNight});
  @override
  State<Home> createState() => _HomeState();
}

class _HomeState extends State<Home> {
  final map = MapController();
  List<Road> roads = [];
  final snapshot = TrafficSnapshot();
  Map<String, num?> get values => snapshot.values;
  Map<String, String> get status => snapshot.status;
  bool active = false;
  Timer? timer;
  int selected = -1;
  final google = GoogleMapController();
  Screen view = Screen.parking;
  bool get overview => view == Screen.overview;
  bool get subwayMode => view == Screen.subway;
  bool get parkingMode => !subwayMode;
  // ?weather=clear|cloud|fog|rain|snow in the address shows a sample effect, marked as such.
  final Sky? sampleSky = Sky.values.asNameMap()[Uri.base.queryParameters['weather']];
  late NightWeather? weather = sampleSky == null ? null : NightWeather(sampleSky!, null, sample: true);
  Timer? weatherTimer;

  Future<void> refreshWeather() async {
    if (sampleSky != null || !parkingPageVisible) return;
    NightWeather? next;
    try {
      next = NightWeather.parse(await request('/api/weather/now'), koreaNow());
    } catch (_) {
      // No weather: the night screen stays plain.
    }
    if (mounted) setState(() => weather = next);
  }
  final subway = SubwayPreview();
  Timer? subwayTimer;

  void selectView(Screen next) {
    if (next == view) return;
    subwayTimer?.cancel();
    setState(() {
      view = next;
      if (MediaQuery.sizeOf(context).width < 720) {
        moved = false;
        fitted = null;
      }
      forecastHour = subwayMode ? 1 : 0;
    });
    google.interactive(!overview);
    if (next != Screen.parking) {
      refreshSubway();
      subwayTimer = Timer.periodic(const Duration(minutes: 1), (_) => refreshSubway());
    }
    if (next != Screen.subway) refreshParking();
  }

  Future<void> refreshSubway() async {
    await subway.refresh(() {
      if (mounted && view != Screen.parking) setState(() {});
    });
  }

  bool gangnamSplit = false;
  double gangnamZoom = 11;
  bool splitGangnam(double zoom) {
    // Web Mercator vertical pixel separation at Gangnam latitude.
    final gap = 0.00165 * 256 * (1 << zoom.floor()) / (360 * .793);
    return zoom >= 15 && gap >= (gangnamSplit ? 60 : 76);
  }
  void updateGangnamZoom(double zoom) {
    gangnamZoom = zoom;
    final split = splitGangnam(zoom);
    if (split != gangnamSplit) setState(() => gangnamSplit = split);
  }
  bool get separateGangnam => splitGangnam(gangnamZoom);
  int forecastHour = 0;
  final parking = ParkingComparisonData();
  final parkingCars = ParkingCars();
  Timer? parkingTimer;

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
      moved = true;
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
    unawaited(refreshWeather());
    weatherTimer = Timer.periodic(const Duration(seconds: 30), (_) => refreshWeather());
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
    weatherTimer?.cancel();
    subwayTimer?.cancel();
    parkingTimer?.cancel();
    timer?.cancel();
    map.dispose();
    super.dispose();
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
      small ? 48 : 96,
      small ? 130 : 110,
      small ? 48 : 96,
      small ? 260 : 230,
    ),
  );
  // A phone starts close to Yeouido, where both car parks would overlap on the full map.
  CameraFit startFit(bool small) => !small || subwayMode ? fit(small) : CameraFit.coordinates(
    coordinates: points.sublist(1, 4), maxZoom: 14, padding: const EdgeInsets.fromLTRB(70, 190, 70, 330));
  Size? fitted;
  bool moved = false;
  void fitStart(Size size, bool small) {
    if (provider == 'google' || moved || size == fitted || size.isEmpty) return;
    fitted = size;
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted && provider != 'google') map.fitCamera(startFit(small));
    });
  }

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
        builder: (_) => Theme(data: Look.day.theme, child: Forecast(p, i == 4 ? 1 : 0, focus)),
      );
    } finally {
      google.interactive(!overview);
    }
    if (mounted) setState(() => selected = -1);
  }

  Widget marker(int i) {
    if (i == 2 || i == 3) {
      final lot = i == 2 ? 1 : 3;
      final value = parkingMode ? parking.value(lot, forecastHour) : null;
      final old = value != null && parking.old(lot, forecastHour);
      return Align(alignment: Alignment.bottomCenter, child: Tooltip(
        message: '여의도 $lot주차장${old ? ' · 이전 자료' : ''}',
        child: GestureDetector(onTap: () => open(i), child: ParkingPill(
          name: 'P$lot', value: value == null ? null : '${fmt(value)}${old ? ' *' : ''}', selected: selected == i,
          color: parkingMode && value != null ? parkingLevel(lot, value).color : navy)),
      ));
    }
    final here = selected == i || (i == 5 && (selected == 0 || selected == 4));
    return Center(child: Tooltip(
      message: const ['강남역 (2호선)', '여의도역 (5·9호선)', '', '', '강남역 (신분당선)', '강남역 (2호선·신분당선)'][i],
      child: GestureDetector(onTap: () => open(i == 5 ? 0 : i), child: StationPill(
        name: const ['강남 2', '여의도', '', '', '신분당', '강남역'][i], strong: subwayMode || here)),
    ));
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
      google.interactive(!overview);
    }
  }

  @override
  Widget build(BuildContext context) {
    final size = MediaQuery.sizeOf(context);
    final small = size.width < 720 || size.height < 510;
    fitStart(size, small);
    final look = Look.of(context), wear = look.night ? weather : null;
    Widget panel(Widget child, {double radius = 24}) => PointerInterceptor(
      child: Material(
        elevation: 3,
        shadowColor: const Color(0x551f2a44),
        color: look.card,
        surfaceTintColor: Colors.transparent,
        borderRadius: BorderRadius.circular(radius),
        clipBehavior: Clip.antiAlias,
        child: child,
      ),
    );
    void zoom(int n) {
      if (provider == 'google') {
        google.zoom(n);
      } else {
        moved = true;
        map.move(map.camera.center, (map.camera.zoom + n).clamp(9, 18));
      }
    }

    final sun = sunTimes(koreaNow());
    Widget heading(Color color) => Padding(
      padding: const EdgeInsets.only(left: 18, right: 4),
      child: Row(mainAxisSize: MainAxisSize.min, children: [
        Flexible(child: Text(overview ? '한강공원 주차 예측' : '여의도 주차 · 지하철', overflow: TextOverflow.ellipsis,
          style: TextStyle(fontSize: small ? 15 : 18, fontWeight: FontWeight.w800, color: color))),
        if (weather case final now?) Tooltip(message: '여의도 현재 날씨 · Open-Meteo', child: Padding(
          padding: const EdgeInsets.only(left: 10), child: Row(mainAxisSize: MainAxisSize.min, children: [
            Icon(!look.night && now.sky == Sky.clear ? Icons.wb_sunny : skyIcons[now.sky], size: 15, color: color.withAlpha(200)),
            const SizedBox(width: 4),
            Text(now.label, style: TextStyle(fontSize: 12, color: color.withAlpha(215))),
          ]))),
        IconButton(tooltip: look.night ? '밝은 화면으로' : '야간 화면으로', color: color, iconSize: 20,
          onPressed: () => widget.onNight(!look.night), icon: Icon(look.night ? Icons.light_mode : Icons.dark_mode)),
        PopupMenuButton<String>(
          tooltip: '지도 유형과 지점 바로가기',
          icon: Icon(Icons.menu, color: color, size: 20),
          onSelected: (v) => v == 'auto' ? widget.onNight(null) : v.startsWith('go') ? open(int.parse(v.substring(2))) : selectProvider(v),
          itemBuilder: (_) => [
            for (int i = 0; i < 4; i++) PopupMenuItem(value: 'go$i', child: Text('${names[i]} 상세 보기')),
            const PopupMenuDivider(),
            CheckedPopupMenuItem(value: 'auto', checked: widget.automatic, child: Text('일몰·일출에 맞춰 자동 (${clock(sun.set)} / ${clock(sun.rise)})')),
            const PopupMenuDivider(),
            for (final t in const [('roadmap', '일반 지도'), ('satellite', '위성 지도'), ('hybrid', '혼합 지도')])
              CheckedPopupMenuItem(value: t.$1, checked: provider == 'google' && mapType == t.$1, child: Text(t.$2)),
          ],
        ),
      ]),
    );
    final title = panel(heading(look.text));
    final modes = panel(ModeSwitch(view: view, onChanged: selectView));
    final traffic = panel(Row(mainAxisSize: MainAxisSize.min, children: [
      Flexible(child: InkWell(onTap: details, child: Padding(
        padding: const EdgeInsets.fromLTRB(16, 8, 4, 8),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, mainAxisSize: MainAxisSize.min, children: [
          Row(mainAxisSize: MainAxisSize.min, children: [
            Text('교통량 ', style: TextStyle(fontSize: 12, fontWeight: FontWeight.bold, color: look.text)),
            for (int i = 0; i < 3; i++) ...[
              Icon(Icons.circle, size: 9, color: levels[i]),
              Text(' ${const ['적음', '보통', '많음'][i]} ', style: TextStyle(fontSize: 12, color: look.text)),
            ],
          ]),
          Text('여의도 ${status["yeouido"]} · 강남 ${status["gangnam"]}',
            maxLines: small ? 2 : 1, overflow: TextOverflow.ellipsis, style: TextStyle(fontSize: 11, color: look.soft)),
        ]),
      ))),
      IconButton(tooltip: '교통량 갱신', onPressed: !active ? refresh : null,
        icon: !active ? Icon(Icons.refresh, size: 20, color: look.text)
          : const SizedBox.square(dimension: 16, child: CircularProgressIndicator(strokeWidth: 2))),
    ]), radius: 18);
    final controls = panel(Column(mainAxisSize: MainAxisSize.min, children: [
      IconButton(tooltip: '지도 전체 맞춤', color: look.text, icon: const Icon(Icons.center_focus_strong), onPressed: () => fitPoints([
        ...points, const LatLng(37.546, 126.902), const LatLng(37.516, 127.033)], fit(small))),
      IconButton(tooltip: '확대', color: look.text, onPressed: () => zoom(1), icon: const Icon(Icons.add)),
      IconButton(tooltip: '축소', color: look.text, onPressed: () => zoom(-1), icon: const Icon(Icons.remove)),
    ]), radius: 18);
    void setHour(int h) => setState(() => forecastHour = h);

    return Scaffold(
      body: SafeArea(
        child: Stack(
          children: [
            if (provider == 'google')
              GoogleMapView(
                browserKey: googleKey,
                mapType: mapType,
                night: look.night,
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
                  initialCameraFit: startFit(small),
                  minZoom: 9,
                  maxZoom: 18,
                  interactionOptions: const InteractionOptions(
                    flags: InteractiveFlag.all & ~InteractiveFlag.rotate,
                  ),
                  onPositionChanged: (camera, gesture) {
                    if (gesture) moved = true;
                    updateGangnamZoom(camera.zoom);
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
                          width: i == 2 || i == 3 ? 150 : 90,
                          height: i == 2 || i == 3 ? 52 : 40,
                          alignment: const [Alignment.topCenter, Alignment.bottomCenter, Alignment.topCenter, Alignment.topCenter, Alignment.bottomCenter, Alignment.center][i],
                          child: marker(i),
                        ),
                    ],
                  ),
                ],
              ),
            if (wear != null && !overview) Positioned.fill(child: NightSky(wear.sky)),
            if (!overview) Positioned(top: 14, left: 14, right: 14, child: Wrap(
              alignment: WrapAlignment.spaceBetween, crossAxisAlignment: WrapCrossAlignment.center,
              spacing: 8, runSpacing: 8,
              children: [title, modes],
            )),
            if (!overview) Positioned(left: 14, right: 14, bottom: 14, child: Column(mainAxisSize: MainAxisSize.min, children: [
              Row(crossAxisAlignment: CrossAxisAlignment.end, mainAxisAlignment: MainAxisAlignment.spaceBetween, children: [
                Flexible(child: traffic), const SizedBox(width: 12), controls,
              ]),
              const SizedBox(height: 10),
              panel(Padding(
                padding: EdgeInsets.all(small ? 10 : 16),
                child: subwayMode
                  ? SubwaySheet(data: subway, hour: forecastHour, onHour: setHour, onDetail: open)
                  : ParkingSheet(data: parking, hour: forecastHour, onHour: setHour, onDetail: (lot) => open(lot == 1 ? 2 : 3)),
              ), radius: 20),
            ])),
            if (overview) Positioned.fill(child: PointerInterceptor(child: Material(color: look.page, child: Stack(children: [
              if (wear != null) Positioned.fill(child: NightSky(wear.sky)),
              Column(children: [
                Container(width: double.infinity, color: look.night ? null : look.header, padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
                  child: Wrap(alignment: WrapAlignment.spaceBetween, crossAxisAlignment: WrapCrossAlignment.center, spacing: 8, runSpacing: 8,
                    children: [heading(look.onHeader), modes])),
                Expanded(child: Overview(parking: parking, subway: subway, onDetail: open)),
              ]),
            ])))),
            if (tileError && !overview)
              Positioned(top: small ? 122 : 76, left: 14, right: 14, child: Align(child: panel(Padding(
                padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 6),
                child: Wrap(crossAxisAlignment: WrapCrossAlignment.center, children: [
                  Text(googleKey.isEmpty
                    ? '구글 지도 키가 없어 그림 지도를 보여드립니다.'
                    : '구글 지도를 불러오지 못했습니다. 키 설정과 인터넷 연결을 확인하세요.'),
                  TextButton(onPressed: () => setState(() => tileError = false), child: const Text('닫기')),
                ]),
              )))),
          ],
        ),
      ),
    );
  }
}
