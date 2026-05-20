#include <Arduino.h>
#include <Servo.h>
#include <Wire.h> 
#include <LiquidCrystal_I2C.h>

// --- PIN TANIMLAMALARI ---
const int trigPin = 9;
const int echoPin = 10;
const int buzzerPin = 8;
const int lampPin = 12;
const int servoPin = 6;

Servo myServo;
// LCD adresi (0x27 veya ekranına göre 0x3F) - 16 sütun, 2 satır.
LiquidCrystal_I2C lcd(0x27, 16, 2);

// Zamanlayıcı ve Hafıza Değişkenleri
unsigned long lastSendTime = 0;
String lastColor = "";           // Ekran titremesini önlemek için son durumu tutar
String currentAlarmStatus = "ALARM_ON"; // Python'dan gelen anlık alarm durumu

void setup() {
  Serial.begin(9600);
  
  // Sensör ve Aktüatör Pinleri
  pinMode(trigPin, OUTPUT);
  pinMode(echoPin, INPUT);
  pinMode(buzzerPin, OUTPUT);
  pinMode(lampPin, OUTPUT);
  
  // Servo Başlangıç Konumu
  myServo.attach(servoPin);
  myServo.write(90);

  // LCD İlk Kurulum
  lcd.init();
  lcd.backlight();
  lcd.clear();
  
  // Açılış Ekranı
  lcd.setCursor(0, 0);
  lcd.print("TARET SISTEMI");
  lcd.setCursor(0, 1);
  lcd.print("HAZIR...");
  delay(1500);
  lcd.clear();
}

void loop() {
  // 1. Python'dan Gelen "Renk:Koordinat:AlarmDurumu" Verisini Oku ve Parçala
  if (Serial.available() > 0) {
    String data = Serial.readStringUntil('\n');
    data.trim(); // Satır sonu boşluklarını temizle
    
    // Okuma bittikten sonra seri portun gelen kutusunu tamamen temizler
    while(Serial.available() > 0) { Serial.read(); }  

    // Birinci ayırıcıyı bul (Renk ile Koordinat arası)
    int firstColon = data.indexOf(':');
    if (firstColon != -1) {
      String colorStr = data.substring(0, firstColon);
      
      // İkinci ayırıcıyı bul (Koordinat ile AlarmDurumu arası)
      int secondColon = data.indexOf(':', firstColon + 1);
      if (secondColon != -1) {
        String cxStr = data.substring(firstColon + 1, secondColon);
        currentAlarmStatus = data.substring(secondColon + 1); // "ALARM_ON" veya "ALARM_MUTE"
        
        int cx = cxStr.toInt();

        // Servo Motor Kontrolü (Eğer Python'dan -1 geldiyse motor açısını değiştirme, sabit tut)
        if (cx != -1 && cx > 0 && cx <= 640) {
          int angle = map(cx, 0, 640, 0, 180);
          myServo.write(angle);
        }

        // --- LCD EKRAN KONTROLLERİ ---
        if (currentAlarmStatus == "ALARM_MUTE") {
          // Eğer klavyeden alarm susturulduysa LCD'de özel belirt
          if (lastColor != "ALARM_MUTE_MODU") {
            lcd.clear();
            lcd.setCursor(0, 0);
            lcd.print("SISTEM: ALM MUTE");
            lcd.setCursor(0, 1);
            lcd.print("ALARM DEVRE DISI");
            lastColor = "ALARM_MUTE_MODU";
          }
        } 
        else {
          // Normal Mod (Alarm aktifken LCD göstergeleri)
          if (colorStr != lastColor) {
            lcd.clear();
            
            if (colorStr == "Yok") {
              lcd.setCursor(0, 0);
              lcd.print("HEDEF ARANIYOR");
            } else {
              lcd.setCursor(0, 0);
              lcd.print("HEDEF TESPITTI!");
              lcd.setCursor(0, 1);
              lcd.print("RENK: " + colorStr);
            }
            
            lastColor = colorStr; // Durumu kaydet
          }
        }
      }
    }
  }

  // 2. Mesafe Ölçümü (Her zaman canlı ölçer ve Python'a yollar)
  digitalWrite(trigPin, LOW);
  delayMicroseconds(2);
  digitalWrite(trigPin, HIGH);
  delayMicroseconds(10);
  digitalWrite(trigPin, LOW);
  
  long duration = pulseIn(echoPin, HIGH, 10000); 
  int distance = (duration * 0.034 / 2);

  // 3. Python'a Mesafe Verisini Gönder (200ms zamanlayıcı)
  if (millis() - lastSendTime > 200) {
    Serial.println(distance); 
    lastSendTime = millis();
  }

  // 4. Güvenlik / Alarm Mekanizması
  // Sadece Python'dan MUTE emri gelmediyse VE mesafe 15cm altındaysa alarm çalar
  if (currentAlarmStatus != "ALARM_MUTE" && distance > 0 && distance < 15) {
    digitalWrite(buzzerPin, HIGH);
    digitalWrite(lampPin, HIGH);
  } else {
    digitalWrite(buzzerPin, LOW);
    digitalWrite(lampPin, LOW);
  }
}