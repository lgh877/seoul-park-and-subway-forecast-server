// 낮/야간 색, 서울 일출·일몰 계산.
import 'dart:math' as math;

import 'package:flutter/material.dart';

/// Colours of the day and night screens. Follows the theme brightness.
class Look {
  final bool night;
  final Color page, card, text, soft, fill, pick, onPick, header, onHeader, accent, bar;
  const Look._({required this.night, required this.page, required this.card, required this.text, required this.soft,
    required this.fill, required this.pick, required this.onPick, required this.header, required this.onHeader,
    required this.accent, required this.bar});

  static const day = Look._(night: false, page: Color(0xfff3f7f6), card: Colors.white, text: Color(0xff1f2a44),
    soft: Color(0xff55617c), fill: Color(0xffeef2f8), pick: Color(0xff1f2a44), onPick: Colors.white,
    header: Color(0xff0f5c4d), onHeader: Colors.white, accent: Color(0xff0f5c4d), bar: Color(0xffa9cfc5));
  static const dark = Look._(night: true, page: Color(0xff0e1524), card: Color(0xff1a2438), text: Color(0xffeef3ff),
    soft: Color(0xffa9b6d3), fill: Color(0xff2a3650), pick: Color(0xffffd166), onPick: Color(0xff0e1524),
    header: Color(0xff0e1524), onHeader: Color(0xffeef3ff), accent: Color(0xffffd166), bar: Color(0xff4a6fb5));

  static Look of(BuildContext context) => Theme.of(context).brightness == Brightness.dark ? dark : day;

  ThemeData get theme => ThemeData(
    fontFamily: 'SeoulSans', useMaterial3: true,
    scaffoldBackgroundColor: night ? page : const Color(0xffe9eef5),
    colorScheme: ColorScheme.fromSeed(seedColor: const Color(0xff1f2a44), primary: night ? pick : text,
      onPrimary: onPick, surface: card, onSurface: text, brightness: night ? Brightness.dark : Brightness.light),
  );
}

/// Korean wall clock, stored the same way as the forecast times (UTC fields).
DateTime koreaNow() => DateTime.now().toUtc().add(const Duration(hours: 9));

/// Sunrise and sunset in Yeouido for the Korean calendar day of [day] (sunrise equation, about 1~2 min).
({DateTime rise, DateTime set}) sunTimes(DateTime day) {
  const lat = 37.5285, east = 126.9328, rad = math.pi / 180;
  final n = DateTime.utc(day.year, day.month, day.day).difference(DateTime.utc(2000)).inDays;
  final solar = n - east / 360;
  final m = (357.5291 + .98560028 * solar) % 360 * rad;
  final center = 1.9148 * math.sin(m) + .02 * math.sin(2 * m) + .0003 * math.sin(3 * m);
  final l = (m / rad + center + 282.9372) % 360 * rad;
  final noon = solar + .0053 * math.sin(m) - .0069 * math.sin(2 * l);
  final sinD = math.sin(l) * math.sin(23.4397 * rad), cosD = math.sqrt(1 - sinD * sinD);
  final half = math.acos((math.sin(-.833 * rad) - math.sin(lat * rad) * sinD) / (math.cos(lat * rad) * cosD)) / rad / 360;
  DateTime at(double days) => DateTime.utc(2000, 1, 1, 12).add(Duration(seconds: (days * 86400).round() + 9 * 3600));
  return (rise: at(noon - half), set: at(noon + half));
}

bool isNight(DateTime korea) {
  final sun = sunTimes(korea);
  return korea.isBefore(sun.rise) || !korea.isBefore(sun.set);
}

String clock(DateTime t) => '${t.hour.toString().padLeft(2, '0')}:${t.minute.toString().padLeft(2, '0')}';
