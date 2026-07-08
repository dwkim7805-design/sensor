import os
import sys
import time
import random
import numpy as np
import joblib
from dotenv import load_dotenv

# Load env variables
load_dotenv()

SUPABASE_URL = os.environ.get("SUPABASE_URL")
SUPABASE_ANON_KEY = os.environ.get("SUPABASE_ANON_KEY")

if not SUPABASE_URL or not SUPABASE_ANON_KEY:
    print("[에러] .env 파일에 SUPABASE_URL과 SUPABASE_ANON_KEY가 설정되지 않았습니다.")
    sys.exit(1)

# Initialize Supabase Client
try:
    from supabase import create_client
    supabase = create_client(SUPABASE_URL, SUPABASE_ANON_KEY)
except ImportError:
    print("[에러] 'supabase' 라이브러리가 설치되지 않았습니다. 'pip install supabase'를 실행하세요.")
    sys.exit(1)

# Load AI Anomaly Detection Model
MODEL_PATH = "anomaly_detect_model.pkl"
class HybridAnomalyDetector:
    def __init__(self, model_path):
        self.model = joblib.load(model_path)

    def predict_single(self, temp, humidity, co):
        """
        단일 입력 데이터에 대한 3단계 판정 로직
        결과값: 0 (정상), 1 (경고), 2 (위험)
        """
        features_input = np.array([[temp, humidity, co]])
        iso_pred = self.model.predict(features_input)[0]  # 1: 정상, -1: 이상치
        
        # 3단계 판정 로직
        if iso_pred == -1:
            return 2  # 위험 (모델이 아웃라이어로 판단)
        elif temp >= 40.0:
            return 1  # 경고 (온도가 임계값 40도 초과)
        else:
            return 0  # 정상

try:
    detector = HybridAnomalyDetector(MODEL_PATH)
    print(f"--> AI 모델 '{MODEL_PATH}' 로드 성공.")
except FileNotFoundError:
    print(f"[경고] '{MODEL_PATH}' 모델을 찾을 수 없습니다. 학습(train.py)을 먼저 완료하세요.")
    sys.exit(1)

# Check and set Serial Port
import serial
import serial.tools.list_ports

def get_serial_port():
    # User can specify port in environment variable or command line
    env_port = os.environ.get("ARDUINO_PORT")
    if env_port:
        return env_port
        
    ports = list(serial.tools.list_ports.comports())
    if ports:
        # Return the first available port (e.g. COM3 or /dev/ttyACM0)
        return ports[0].device
    return None

port = get_serial_port()
ser = None

if port:
    try:
        print(f"아두이노 연결 시도 중... 포트: {port}")
        # Default baudrate is 9600 for Arduino
        ser = serial.Serial(port, 9600, timeout=1)
        time.sleep(2)  # Wait for serial port connection to stabilize
        print(f"--> 아두이노 시리얼 포트 {port}에 성공적으로 연결되었습니다.")
    except Exception as e:
        print(f"[경고] 시리얼 포트 연결 실패: {e}")
        print("--> 시뮬레이션 모드로 전환합니다.")
        ser = None
else:
    print("[안내] 활성화된 시리얼(COM) 포트를 찾지 못했습니다.")
    print("--> 시뮬레이션 모드로 전환합니다. (랜덤 데이터 생성 및 Supabase 전송)")

# Main loop
print("==================================================")
print("     실시간 센서 데이터 수신 & Supabase 전송 루프")
print("          (종료하려면 Ctrl + C를 누르세요)")
print("==================================================")

try:
    while True:
        if ser:
            # 1. Serial port mode (Arduino connection)
            try:
                if ser.in_waiting > 0:
                    line = ser.readline().decode('utf-8', errors='ignore').strip()
                    if not line:
                        continue
                        
                    # Parse Arduino output (format example: "25.4,60.2,30.5" or "25.4 60.2 30.5")
                    parts = line.replace(',', ' ').split()
                    if len(parts) != 3:
                        print(f"[오류] 데이터 형식이 올바르지 않습니다 (값 3개 필요): {line}")
                        continue
                        
                    temp = float(parts[0])
                    humidity = float(parts[1])
                    co = float(parts[2])
                    
                    # Anomaly prediction
                    state = detector.predict_single(temp, humidity, co)
                    state_str = ["정상 (0)", "경고 (1)", "위험 (2)"][state]
                    
                    print(f"[시리얼 수신] 온도: {temp:.2f}°C | 습도: {humidity:.2f}% | CO: {co:.2f}ppm -> 판정: {state_str}")
                    
                    # Upload to Supabase
                    supabase.table("sensor_logs2").insert({
                        "temperature_c": temp,
                        "humidity_percent": humidity,
                        "co_ppm": co,
                        "status_code": state
                    }).execute()
                    
            except Exception as e:
                print(f"[오류] 시리얼 통신 또는 데이터 전송 중 에러 발생: {e}")
                time.sleep(2)
        else:
            # 2. Simulation mode (no hardware connected)
            try:
                # 90% normal data, 5% warning (high temp), 5% danger (outliers)
                rand_val = random.random()
                if rand_val < 0.90:
                    # Normal
                    temp = round(random.normalvariate(24.0, 1.5), 2)
                    humidity = round(random.normalvariate(60.0, 2.0), 2)
                    co = round(random.normalvariate(30.0, 2.0), 2)
                elif rand_val < 0.95:
                    # Warning: high temperature (> 40°C)
                    temp = round(random.uniform(40.1, 45.0), 2)
                    humidity = round(random.normalvariate(55.0, 3.0), 2)
                    co = round(random.normalvariate(30.0, 2.0), 2)
                else:
                    # Danger: high CO or outliers
                    temp = round(random.normalvariate(28.0, 3.0), 2)
                    humidity = round(random.normalvariate(75.0, 5.0), 2)
                    co = round(random.uniform(90.0, 150.0), 2) # Outlier CO level
                
                # Anomaly prediction
                state = detector.predict_single(temp, humidity, co)
                state_str = ["정상 (0)", "경고 (1)", "위험 (2)"][state]
                
                print(f"[시뮬레이션 데이터] 온도: {temp:.2f}°C | 습도: {humidity:.2f}% | CO: {co:.2f}ppm -> 판정: {state_str}")
                
                # Upload to Supabase
                supabase.table("sensor_logs2").insert({
                    "temperature_c": temp,
                    "humidity_percent": humidity,
                    "co_ppm": co,
                    "status_code": state
                }).execute()
                print("--> [Supabase] 데이터 저장 완료")
                
                # Send data every 3 seconds in simulation mode
                time.sleep(3)
                
            except Exception as e:
                print(f"[오류] 시뮬레이션 루프 중 에러 발생: {e}")
                time.sleep(3)
                
except KeyboardInterrupt:
    print("\n수신 루프를 종료합니다.")
    if ser:
        ser.close()
        print("시리얼 포트 연결을 닫았습니다.")
