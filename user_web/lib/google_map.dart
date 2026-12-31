import 'dart:convert';
import 'dart:js_interop';
import 'package:flutter/material.dart';
import 'package:web/web.dart' as web;
import 'package:latlong2/latlong.dart';
import 'data.dart';

@JS('seoulGoogle.create')
external JSObject _create(
  web.HTMLElement element,
  JSString key,
  JSFunction tap,
  JSFunction error,
);
@JS('seoulGoogle.update')
external void _update(JSObject handle, JSString data);
@JS('seoulGoogle.move')
external void _move(JSObject handle, JSNumber lat, JSNumber lng, JSNumber zoom);
@JS('seoulGoogle.zoom')
external void _zoom(JSObject handle, JSNumber delta);
@JS('seoulGoogle.fit')
external void _fit(JSObject handle, JSString points);
@JS('seoulGoogle.interactive')
external void _interactive(JSObject handle, JSBoolean enabled);
@JS('seoulGoogle.destroy')
external void _destroy(JSObject handle);

class GoogleMapController {
  JSObject? handle;
  void interactive(bool enabled) {
    final h = handle;
    if (h != null) _interactive(h, enabled.toJS);
  }

  void move(LatLng p, double zoom) {
    final h = handle;
    if (h != null) _move(h, p.latitude.toJS, p.longitude.toJS, zoom.toJS);
  }

  void zoom(int delta) {
    final h = handle;
    if (h != null) _zoom(h, delta.toJS);
  }

  void fit(List<LatLng> points) {
    final h = handle;
    if (h != null) _fit(h, jsonEncode(points.map(_point).toList()).toJS);
  }
}

Map<String, double> _point(LatLng p) => {'lat': p.latitude, 'lng': p.longitude};

class GoogleMapView extends StatefulWidget {
  final String browserKey;
  final String mapType;
  final bool night;
  final GoogleMapController controller;
  final List<Road> roads;
  final Map<String, num?> values;
  final int selected;
  final Map<String, String> parkingLabels;
  final List<Map<String, dynamic>> parkingCars;
  final void Function(int) onTap;
  final VoidCallback onError;
  const GoogleMapView({
    super.key,
    required this.browserKey,
    this.mapType = 'roadmap',
    this.night = false,
    required this.controller,
    required this.roads,
    required this.values,
    required this.selected,
    this.parkingLabels = const {},
    this.parkingCars = const [],
    required this.onTap,
    required this.onError,
  });
  @override
  State<GoogleMapView> createState() => _GoogleMapViewState();
}

class _GoogleMapViewState extends State<GoogleMapView> {
  JSObject? handle;
  String? last;
  void sync() {
    final h = handle;
    if (h == null) return;
    final data = jsonEncode({
      'mapType': widget.mapType,
      'night': widget.night,
      'selected': widget.selected,
      'parkingLabels': widget.parkingLabels,
      'parkingCars': widget.parkingCars,
      'reducedMotion': MediaQuery.disableAnimationsOf(context),
      'roads': [
        for (final r in widget.roads)
          for (final d in r.dirs)
            {
              'path': r.route(d).map(_point).toList(),
              'value': widget.values['${r.id}_$d'],
              'density': density(widget.values['${r.id}_$d']),
              'stroke': r.info['stroke'],
            },
      ],
    });
    if (data != last) {
      last = data;
      _update(h, data.toJS);
    }
  }

  @override
  void didUpdateWidget(covariant GoogleMapView oldWidget) {
    super.didUpdateWidget(oldWidget);
    sync();
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    sync();
  }

  @override
  void dispose() {
    final h = handle;
    if (h != null) _destroy(h);
    if (widget.controller.handle == h) widget.controller.handle = null;
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => HtmlElementView.fromTagName(
    tagName: 'div',
    onElementCreated: (Object element) {
      if (!mounted) return;
      final el = element as web.HTMLElement;
      el.style.width = '100%';
      el.style.height = '100%';
      final h = _create(
        el,
        widget.browserKey.toJS,
        ((JSNumber i) {
          if (mounted) widget.onTap(i.toDartInt);
        }).toJS,
        (() {
          if (mounted)
            WidgetsBinding.instance.addPostFrameCallback((_) {
              if (mounted) widget.onError();
            });
        }).toJS,
      );
      handle = h;
      widget.controller.handle = h;
      sync();
    },
  );
}
