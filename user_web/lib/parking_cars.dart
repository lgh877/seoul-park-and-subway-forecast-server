import 'dart:math';
import 'package:flutter/material.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:latlong2/latlong.dart';
import 'package:web/web.dart' as web;
import 'parking_comparison.dart';

bool get parkingPageVisible => !web.document.hidden;

// Approximate visual masks, north at the top. # is a usable cell.
// Adjust centers and masks against the map if needed.
const parkingMasks = <int, List<String>>{
  1: [
    '........#.............',
    '.......###............',
    '...##.###.#...........',
    '..##..##.###..........',
    '..#..#..###.#.........',
    '....##.###.###........',
    '...##.###.###.#.......',
    '......##..##.###......',
    '.....##.....###.#.....',
    '.....#....####.###....',
    '....#....###..###.....',
    '....##..###.####.##...',
    '.....#..##.####.###...',
    '......#...###..###.#..',
    '.......#.###.##.#.###.',
    '.......##.#.###..###..',
    '........##.###.####...',
    '.........##.#.###.....',
    '..........##.###.#....',
    '...........#..#.##....',
    '............#..##.....',
    '............##.#......',
    '.............##.......',
    '..............#.......',
  ],
  3: [
    '......................',
    '...##.................',
    '...##.##..............',
    '...##.#.##............',
    '...#.##.##.#..........',
    '..##.##.#.##.##.......',
    '..##.####.##.#.##.....',
    '..##.#.##.####.##.....',
    '..#.##.##.#.##.##.#...',
    '.##.##.#.##.##.#.##.#.',
    '.##.#.##.##.#.##.##.#.',
    '.#..#.##.#.##.##.#..#.',
    '...##.##.#.##.##.#.##.',
    '....#.#.##.##.#.##.##.',
    '........##.#.##.##.#..',
    '..........##.##.#.##..',
    '...........#.#.##.##..',
    '......##.#.....##.#...',
    '.........#.#.....##...',
    '...........#.#........',
    '.............##.#.....',
    '...............##.#...',
    '.................##...',
    '......................',
  ],
};
const parkingCenters = <int, LatLng>{
  1: LatLng(37.52249247, 126.93985183),
  3: LatLng(37.53220008, 126.92398217),
};

class ParkingCars {
  final _random = Random();
  final _cache = <String, String>{};
  final _origins = <String, DateTime>{};
  static const cars = ['🚗', '🚓', '🚕', '🚙', '🚐', '🚚', '🚛'];

  String _generate(int lot, num available) {
    final mask = parkingMasks[lot]!;
    final cells = <int>[];
    var index = 0;
    for (final row in mask) {
      for (final c in row.codeUnits) {
        if (c == 35) cells.add(index);
        index++;
      }
    }
    final capacity = lot == 1 ? 462 : 785;
    final ratio = (1 - available / capacity).clamp(0.0, 1.0);
    cells.shuffle(_random);
    final occupied = cells.take((cells.length * ratio).round()).toSet();
    index = 0;
    return mask.map((row) => row.codeUnits.map((_) =>
      occupied.contains(index++) ? cars[_random.nextInt(cars.length)] : '\u3000'
    ).join()).join('\n');
  }

  List<Map<String, dynamic>> layouts(ParkingComparisonData data, int hour) {
    final result = <Map<String, dynamic>>[];
    for (final lot in [1, 3]) {
      final value = data.value(lot, hour);
      final target = data.time(lot, hour);
      if (value == null || target == null || (hour == 0 && data.old(lot, hour))) continue;
      final origin = hour == 0 ? target : data.forecasts[lot]!.first.date.subtract(const Duration(hours: 1));
      final group = '$lot/${hour == 0}/';
      if (_origins[group] != origin) {
        _cache.removeWhere((key, _) => key.startsWith(group));
        _origins[group] = origin;
      }
      final key = '$group$origin/$target/$value';
      final text = _cache.putIfAbsent(key, () => _generate(lot, value));
      final center = parkingCenters[lot]!;
      result.add({'lot': lot, 'lat': center.latitude, 'lng': center.longitude, 'text': text});
    }
    return result;
  }
}

class ParkingCarsLayer extends StatelessWidget {
  final List<Map<String, dynamic>> layouts;
  const ParkingCarsLayer({super.key, required this.layouts});
  @override
  Widget build(BuildContext context) {
    final zoom = MapCamera.of(context).zoom;
    if (zoom < 17) return const SizedBox.shrink();
    final font = 7.0 * pow(2, zoom - 17).toDouble();
    return IgnorePointer(child: MarkerLayer(markers: [
      for (final layout in layouts) Marker(
        point: LatLng(layout['lat'] as double, layout['lng'] as double),
        width: font * 28, height: font * 26,
        child: Center(child: Text(layout['text'] as String,
          textAlign: TextAlign.left, softWrap: false,
          style: TextStyle(fontFamily: 'monospace', fontSize: font, height: 1),
        )),
      ),
    ]));
  }
}
