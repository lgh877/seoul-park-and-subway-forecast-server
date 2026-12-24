import 'package:flutter/material.dart';
import 'admin.dart';
import 'chart.dart';

void main() => runApp(
  MaterialApp(
    debugShowCheckedModeBanner: false,
    title: '서울 이동 예측 · 관리자',
    theme: ThemeData(
      fontFamily: 'SeoulSans',
      colorScheme: ColorScheme.fromSeed(seedColor: blue, primary: blue),
      scaffoldBackgroundColor: const Color(0xfff1f5f9),
      useMaterial3: true,
    ),
    home: const Admin(),
  ),
);
