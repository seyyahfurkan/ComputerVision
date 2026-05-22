import cv2
import numpy as np
import serial
import time
import math

class UltimateSecurityTurret:
    def __init__(self):
        # --- AYARLAR ---
        self.SERIAL_PORT = 'COM4'
        self.BAUD_RATE = 9600
        self.CAM_WIDTH = 640
        self.CAM_HEIGHT = 480
        
        # --- MOD VE KONTROL DEĞİŞKENLERİ ---
        self.current_mode = 1          # Varsayılan: Mod 1 (Taret)
        self.search_paused = True      # Mod 1 için: Arama açılışta KAPALI
        self.alarm_muted = True        # Mod 1 için: Alarm açılışta SESSİZ
        self.servo_paused = True       # Mod 1 için: Servo açılışta KİLİTLİ
        
        self.radar_frozen = False      # Mod 2 için: Tarama dondurma ('s' tuşu)
        
        # --- VERİ VE GRAFİK HAFIZASI ---
        self.last_sent_data = ""
        self.last_serial_send_time = 0 
        self.smooth_cx = self.CAM_WIDTH // 2
        self.current_distance = 0      
        self.last_printed_color = "Başlangıç"
        
        # Radar Grafik Geçmişi (Açı -> Mesafe)
        self.radar_history = {}
        self.radar_angle = 90          # Arduino'dan gelecek anlık açı
        
        self.arduino = self._initialize_serial()
        self.cap = self._initialize_camera()

    def _initialize_serial(self):
        try:
            conn = serial.Serial(self.SERIAL_PORT, self.BAUD_RATE, timeout=0.1)
            time.sleep(2)
            print(f"[SİSTEM] {self.SERIAL_PORT} Bağlantısı Başarılı.")
            return conn
        except:
            print("[UYARI] Arduino Bağlanamadı. Simülasyon modunda çalışıyor.")
            return None

    def _initialize_camera(self):
        cap = cv2.VideoCapture(0)
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.CAM_WIDTH)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.CAM_HEIGHT)
        return cap

    def read_arduino_data(self):
        """Arduino'dan gelen verileri okur (Mesafe veya Radar paketleri)."""
        if self.arduino and self.arduino.in_waiting > 0:
            try:
                line = self.arduino.readline().decode('utf-8').strip()
                # Mod 2 Radar Verisi: "RADAR:ACIK:MESAFE"
                if line.startswith("RADAR:"):
                    parts = line.split(":")
                    if len(parts) == 3:
                        self.radar_angle = int(parts[1])
                        self.current_distance = int(parts[2])
                        # Grafik arayüzü için geçmişe kaydet
                        self.radar_history[self.radar_angle] = self.current_distance
                # Mod 1 Mesafe Verisi: Sadece sayı
                elif line.isdigit():
                    self.current_distance = int(line)
            except:
                pass

    def draw_hud_corners(self, img, x, y, w, h, color, length=20, t=3):
        cv2.line(img, (x, y), (x + length, y), color, t)
        cv2.line(img, (x, y), (x, y + length), color, t)
        cv2.line(img, (x + w, y), (x + w - length, y), color, t)
        cv2.line(img, (x + w, y), (x + w, y + length), color, t)
        cv2.line(img, (x, y + h), (x + length, y + h), color, t)
        cv2.line(img, (x, y + h), (x, y + h - length), color, t)
        cv2.line(img, (x + w, y + h), (x + w - length, y + h), color, t)
        cv2.line(img, (x + w, y + h), (x + w, y + h - length), color, t)

    def draw_hud_interface(self, frame):
        overlay = frame.copy()
        cv2.rectangle(overlay, (10, self.CAM_HEIGHT - 70), (self.CAM_WIDTH - 10, self.CAM_HEIGHT - 10), (20, 20, 20), -1)
        cv2.addWeighted(overlay, 0.5, frame, 0.5, 0, frame)

        color_hud = (150, 150, 150)
        cv2.line(frame, (20, 20), (50, 20), color_hud, 1)
        cv2.line(frame, (20, 20), (20, 50), color_hud, 1)
        cv2.line(frame, (self.CAM_WIDTH - 20, 20), (self.CAM_WIDTH - 50, 20), color_hud, 1)
        cv2.line(frame, (self.CAM_WIDTH - 20, 20), (self.CAM_WIDTH - 20, 50), color_hud, 1)

        is_intrusion = (self.current_distance < 15 and self.current_distance != 0)
        
        if self.alarm_muted:
            status_msg = "ALARM: MUTED"
            status_color = (0, 165, 255) 
        else:
            status_msg = "!!! ALERT: INTRUSION !!!" if is_intrusion else "SYSTEM: STANDBY"
            status_color = (0, 0, 255) if is_intrusion else (0, 255, 0)
        
        cv2.putText(frame, f"RANGE: {self.current_distance} CM", (30, self.CAM_HEIGHT - 35), 
                    cv2.FONT_HERSHEY_DUPLEX, 0.7, (255, 255, 255), 1)
        cv2.putText(frame, status_msg, (250, self.CAM_HEIGHT - 35), 
                    cv2.FONT_HERSHEY_DUPLEX, 0.7, status_color, 1)

        mode_text = "SERVO: FROZEN" if self.servo_paused else "AUTO_TRACKING_MODE_V2"
        mode_color = (0, 0, 255) if self.servo_paused else (200, 200, 200)
        cv2.putText(frame, mode_text, (self.CAM_WIDTH - 260, 30), 
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, mode_color, 1)

    def draw_searching_panel(self, frame):
        overlay = frame.copy()
        cv2.rectangle(overlay, (10, 15), (250, 55), (15, 15, 15), -1)
        cv2.addWeighted(overlay, 0.6, frame, 0.4, 0, frame)
        text = "SEARCH: DISABLED" if self.search_paused else "TARGET: SEARCHING..."
        color = (0, 0, 255) if self.search_paused else (0, 165, 255)
        cv2.putText(frame, text, (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 1)

    def draw_radar_screen(self):
        """Mod 2 için tamamen matematiksel askeri radar ekranı çizer."""
        radar = np.zeros((self.CAM_HEIGHT, self.CAM_WIDTH, 3), dtype=np.uint8)
        center_x = self.CAM_WIDTH // 2
        center_y = self.CAM_HEIGHT - 50
        max_radius = self.CAM_HEIGHT - 80

        # Radar Izgara Çemberleri (50cm, 100cm, 150cm simülasyonu)
        for r in [max_radius, int(max_radius*0.66), int(max_radius*0.33)]:
            cv2.circle(radar, (center_x, center_y), r, (0, 80, 0), 1)
        
        # Açı Çizgileri (30, 60, 90, 120, 150 dereceler)
        for a in [30, 60, 90, 120, 150]:
            rad = math.radians(a)
            x = int(center_x + max_radius * math.cos(rad))
            y = int(center_y - max_radius * math.sin(rad))
            cv2.line(radar, (center_x, center_y), (x, y), (0, 50, 0), 1)

        # Geçmiş Engelleri Kırmızı Nokta Olarak Çizme
        for angle, dist in list(self.radar_history.items()):
            if 0 < dist < 40: # Sadece 40 cm altındaki engeller ekrana düşsün
                rad = math.radians(angle)
                scaled_dist = (dist / 40.0) * max_radius
                ex = int(center_x + scaled_dist * math.cos(rad))
                ey = int(center_y - scaled_dist * math.sin(rad))
                cv2.circle(radar, (ex, ey), 5, (0, 0, 255), -1)

        # Anlık Tarama Çizgisi (Yeşil)
        current_rad = math.radians(self.radar_angle)
        tx = int(center_x + max_radius * math.cos(current_rad))
        ty = int(center_y - max_radius * math.sin(current_rad))
        cv2.line(radar, (center_x, center_y), (tx, ty), (0, 255, 0), 2)

        # Yazı ve Bilgi Paneli
        cv2.putText(radar, "=== MILITARY RADAR OS ===", (30, 40), cv2.FONT_HERSHEY_DUPLEX, 0.7, (0, 255, 0), 1)
        freeze_status = "RADAR: FROZEN" if self.radar_frozen else "RADAR: SCANNING"
        f_color = (0, 0, 255) if self.radar_frozen else (0, 255, 0)
        cv2.putText(radar, freeze_status, (30, 70), cv2.FONT_HERSHEY_SIMPLEX, 0.5, f_color, 1)
        cv2.putText(radar, f"ANGLE: {self.radar_angle} DEG | DIST: {self.current_distance} CM", 
                    (30, self.CAM_HEIGHT - 15), cv2.FONT_HERSHEY_DUPLEX, 0.6, (255, 255, 255), 1)
        
        return radar

    def send_mode_or_data(self, label, coord):
        """Arduino'ya o anki moda göre paket gönderir."""
        current_time = time.time()
        if current_time - self.last_serial_send_time > 0.08: 
            
            if self.current_mode == 2:
                freeze_status = "FREEZE" if self.radar_frozen else "SCAN"
                data_to_send = f"MODE2:{freeze_status}:0"
            else:
                alarm_status = "ALARM_MUTE" if self.alarm_muted else "ALARM_ON"
                if self.search_paused:
                    data_to_send = f"SEARCH_OFF:{coord}:{alarm_status}"
                else:
                    data_to_send = f"{label}:{coord}:{alarm_status}"
            
            if data_to_send != self.last_sent_data:
                if self.arduino:
                    try:
                        self.arduino.write(f"{data_to_send}\n".encode())
                    except:
                        pass
                self.last_sent_data = data_to_send
            self.last_serial_send_time = current_time

    def process_frame(self, frame):
        if self.search_paused:
            self.draw_searching_panel(frame)
            self.draw_hud_interface(frame)
            self.send_mode_or_data("SEARCH_OFF", -1)
            if self.last_printed_color != "SEARCH_OFF":
                print("[SİSTEM] Kamera Araması Devre Dışı.")
                self.last_printed_color = "SEARCH_OFF"
            return frame, np.zeros((self.CAM_HEIGHT, self.CAM_WIDTH), dtype=np.uint8)

        # --- HSV MASKELERİNİN TANIMLANMASI (HATA ÇÖZÜMÜ) ---
        blurred = cv2.GaussianBlur(frame, (5, 5), 0)
        hsv = cv2.cvtColor(blurred, cv2.COLOR_BGR2HSV)
        
        # Ten rengini engellemek için minimum doygunluk (S) ve parlaklık (V) tabanları yükseltildi.
        m_mavi = cv2.inRange(hsv, np.array([100, 120, 100]), np.array([130, 255, 255]))
        m_yesil = cv2.inRange(hsv, np.array([40, 100, 80]), np.array([85, 255, 255]))
        m_sari = cv2.inRange(hsv, np.array([22, 120, 120]), np.array([30, 255, 255]))
        
        # Kırmızı filtre ten rengini en çok tetikleyen yer olduğu için alt limitler iyice daraltıldı
        m_kirmizi = cv2.add(
            cv2.inRange(hsv, np.array([0, 140, 100]), np.array([7, 255, 255])),
            cv2.inRange(hsv, np.array([170, 140, 100]), np.array([180, 255, 255]))
        )

        masks = [(m_kirmizi, "Kirmizi"), (m_mavi, "Mavi"), (m_yesil, "Yesil"), (m_sari, "Sari")]

        # --- EN BÜYÜK HEDEFİ BULMA ALGORİTMASI ---
        max_area = 0
        best_mask = np.zeros((self.CAM_HEIGHT, self.CAM_WIDTH), dtype=np.uint8)
        res_display = "Yok"
        target_box = None
        target_center = None
        largest_contour = None

        # Sıralamadan bağımsız olarak TÜM maskeleri tek tek tarıyoruz
        for mask, name in masks:
            # Gürültü temizleme (Daha temiz bir algılama için 2 iterasyon erozyon/dilasyon)
            mask = cv2.erode(mask, None, iterations=2)
            mask = cv2.dilate(mask, None, iterations=2)
            
            contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            if contours:
                largest = max(contours, key=cv2.contourArea)
                area = cv2.contourArea(largest)
                
                # Ten rengini ve gürültüleri elemek için alan sınırını 2500 piksele çektik
                if area > 2500 and area > max_area:
                    max_area = area
                    res_display = name
                    best_mask = mask
                    largest_contour = largest
                    
                    x, y, w, h = cv2.boundingRect(largest)
                    target_box = (x, y, w, h)
                    
                    M = cv2.moments(largest)
                    if M["m00"] > 0:
                        cx = int(M["m10"] / M["m00"])
                        cy = int(M["m01"] / M["m00"])
                        target_center = (cx, cy)

        # Döngü bitti! Listeden bağımsız olarak EKRANDAKİ EN BÜYÜK nesne seçildi.
        if target_center and not self.servo_paused:
            if max_area < 4000:
                dynamic_alpha = 0.7
            elif max_area < 12000:
                dynamic_alpha = 0.4
            else:
                dynamic_alpha = 0.15
            self.smooth_cx = int(self.smooth_cx * (1 - dynamic_alpha) + target_center[0] * dynamic_alpha)

        sending_cx = -1 if self.servo_paused else self.smooth_cx
        self.send_mode_or_data(res_display, sending_cx)

        # --- TERMİNAL LOGLAMA (Sadece Değişimde) ---
        if res_display != self.last_printed_color:
            if res_display == "Yok":
                print("[SİSTEM] Hedef Kaybedildi. Aranıyor...")
            else:
                print(f"[YENİ HEDEF] En Belirgin Renk Seçildi: {res_display} (Alan: {int(max_area)})")
            self.last_printed_color = res_display

        # --- DİNAMİK HUD ÇİZİMLERİ ---
        if target_box and target_center:
            x, y, w, h = target_box
            cv2.drawContours(frame, [largest_contour], -1, (0, 255, 0), 1)
            self.draw_hud_corners(frame, x, y, w, h, (0, 255, 0))
            cv2.drawMarker(frame, target_center, (0, 0, 255), cv2.MARKER_CROSS, 20, 2)
            cv2.putText(frame, f"LOCKED | {res_display.upper()}", 
                        (x, y - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 1)
        else:
            self.draw_searching_panel(frame)

        self.draw_hud_interface(frame)
        return frame, best_mask

    def run(self):
        print("\n=== ÇİFT MODLU SİSTEM BAŞLATILDI ===")
        print("[MOD TUŞLARI]: '1' -> Taret Modu | '2' -> Radar Modu")
        print("[MOD 1 TUŞLARI]: 'w' -> Arama | 'e' -> Alarm | 'r' -> Servo")
        print("[MOD 2 TUŞLARI]: 's' -> Taramayı Dondur / Devam Ettir")
        
        while True:
            self.read_arduino_data()
            
            # --- MOD 1: TARET MODU GÖRSELLEŞTİRME ---
            if self.current_mode == 1:
                ret, frame = self.cap.read()
                if not ret: break
                frame = cv2.flip(frame, 1)
                
                processed, mask = self.process_frame(frame)
                cv2.imshow("Security Turret OS", processed)
                cv2.imshow("Maske (HSV Filtresi)", mask)
                
            # --- MOD 2: RADAR MODU GÖRSELLEŞTİRME ---
            else:
                try:
                    cv2.destroyWindow("Maske (HSV Filtresi)")
                except: pass
                
                radar_frame = self.draw_radar_screen()
                cv2.imshow("Security Turret OS", radar_frame)
                self.send_mode_or_data("RADAR", 0)

            # --- KLAVYE DİNLEME ---
            key = cv2.waitKey(1) & 0xFF
            if key == ord('q') or key == ord('Q'): 
                break
            
            # Üst Mod Değişimleri
            elif key == ord('1'):
                if self.current_mode != 1:
                    self.current_mode = 1
                    print("\n[MOD GEÇİŞİ] -> MOD 1: RENK TAKİP TARETİ")
            elif key == ord('2'):
                if self.current_mode != 2:
                    self.current_mode = 2
                    self.radar_history.clear() 
                    print("\n[MOD GEÇİŞİ] -> MOD 2: RADAR SİSTEMİ")
            
            # Moda Özel Tuş Tetiklemeleri
            elif self.current_mode == 1:
                if key == ord('w') or key == ord('W'): 
                    self.search_paused = not self.search_paused
                    print(f"[KLAVYE] Arama Modu: {'AKTİF' if not self.search_paused else 'KAPALI'}")
                elif key == ord('e') or key == ord('E'): 
                    self.alarm_muted = not self.alarm_muted
                    print(f"[KLAVYE] Buzzer Alarmı: {'AKTİF' if not self.alarm_muted else 'SESSİZ'}")
                elif key == ord('r') or key == ord('R'): 
                    self.servo_paused = not self.servo_paused
                    print(f"[KLAVYE] Servo Takibi: {'AKTİF' if not self.servo_paused else 'DONDURULDU'}")
            
            elif self.current_mode == 2:
                if key == ord('s') or key == ord('S'):
                    self.radar_frozen = not self.radar_frozen
                    print(f"[KLAVYE] Radar Taraması: {'DONDURULDU' if self.radar_frozen else 'DEVAM EDİYOR'}")
        
        self.cap.release()
        cv2.destroyAllWindows()
        if self.arduino: self.arduino.close()

if __name__ == "__main__":
    UltimateSecurityTurret().run()