import os
import pandas as pd
import numpy as np
from sklearn.model_selection import train_test_split
import joblib
from dotenv import load_dotenv


# 1. 데이터 로드 및 분할 (학습과 동일한 시드 사용)
file_path = "synthetic_sensor_data3.csv"
data = pd.read_csv(file_path)

# 특성 선택
features = ['Temperature_C', 'Humidity_Percent', 'CO_ppm']
X = data[features]

# 학습/테스트 분할 (학습 스크립트와 동일하게 20%를 테스트 데이터로 설정)
_, X_test = train_test_split(X, test_size=0.2, random_state=42)


# 2. 하이브리드 탐지 클래스 정의
class HybridAnomalyDetector:
    def __init__(self, model_path):
        # 학습 완료된 Isolation Forest 모델 로드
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
            return 2  # 위험
        elif temp >= 40.0:
            return 1  # 경고
        else:
            return 0  # 정상

    def predict_batch(self, df):
        """
        데이터프레임 또는 2D array 입력에 대한 배치 3단계 판정
        """
        iso_preds = self.model.predict(df)  # 1: 정상, -1: 이상치
        
        if isinstance(df, pd.DataFrame):
            temps = df['Temperature_C'].values
        else:
            temps = df[:, 0]
            
        results = []
        for temp, pred in zip(temps, iso_preds):
            if pred == -1:
                results.append(2)  # 위험
            elif temp >= 40.0:
                results.append(1)  # 경고
            else:
                results.append(0)  # 정상
        return np.array(results)


# 3. 모델 테스트 및 집계
try:
    detector = HybridAnomalyDetector("anomaly_detect_model.pkl")
    print("성공적으로 'anomaly_detect_model.pkl' 모델을 로드했습니다.")
except FileNotFoundError:
    print("[에러] 'anomaly_detect_model.pkl' 파일이 없습니다. 먼저 train.py를 실행하여 모델을 학습하고 저장하세요.")
    exit(1)

test_predictions = detector.predict_batch(X_test)

unique, counts = np.unique(test_predictions, return_counts=True)
count_dict = dict(zip(unique, counts))

print("\n=== 테스트 데이터 예측 결과 집계 ===")
print(f"정상 (0): {count_dict.get(0, 0)}개")
print(f"경고 (1): {count_dict.get(1, 0)}개")
print(f"위험 (2): {count_dict.get(2, 0)}개")
print("===================================\n")


# Supabase에 테스트 데이터 결과 저장 함수
def save_predictions_to_supabase(X, preds):
    load_dotenv()
    url = os.environ.get("SUPABASE_URL")
    key = os.environ.get("SUPABASE_ANON_KEY")
    if not url or not key:
        print("[경고] Supabase URL 또는 Key가 설정되지 않았습니다. .env 파일을 확인해 주세요.")
        return
        
    try:
        from supabase import create_client
        supabase = create_client(url, key)
        
        records = []
        if isinstance(X, pd.DataFrame):
            temps = X['Temperature_C'].values
            humidities = X['Humidity_Percent'].values
            cos = X['CO_ppm'].values
        else:
            temps = X[:, 0]
            humidities = X[:, 1]
            cos = X[:, 2]
            
        for t, h, c, p in zip(temps, humidities, cos, preds):
            records.append({
                "temperature_c": float(t),
                "humidity_percent": float(h),
                "co_ppm": float(c),
                "status_code": int(p)
            })
            
        print("Supabase ('sensor_logs2' 테이블)에 테스트 데이터 저장 중...")
        # 500개 단위 벌크 인서트
        chunk_size = 500
        for i in range(0, len(records), chunk_size):
            chunk = records[i:i + chunk_size]
            supabase.table("sensor_logs2").insert(chunk).execute()
        print(f"--> 성공적으로 {len(records)}개의 테스트 결과를 'sensor_logs2' 테이블에 저장했습니다.\n")
    except Exception as e:
        print(f"--> [에러] Supabase에 데이터를 저장하는 중 오류 발생: {e}\n")

# 테스트 데이터 결과 업로드 수행
save_predictions_to_supabase(X_test, test_predictions)



# 4. 인터랙티브 테스트 루프
def interactive_test(detector):
    print("==================================================")
    print("   실시간 하이브리드 이상치 탐지 인터랙티브 테스트")
    print("   (종료하려면 'exit' 또는 'q'를 입력하세요)")
    print("==================================================")
    
    while True:
        try:
            user_input = input("\n온도(C), 습도(%), CO(ppm)를 공백으로 구분하여 입력하세요 (예: 25.4 60.2 30.5): ").strip()
            if user_input.lower() in ['exit', 'q']:
                print("인터랙티브 테스트를 종료합니다.")
                break
                
            parts = user_input.split()
            if len(parts) != 3:
                print("[에러] 반드시 3개의 숫자(온도, 습도, CO 농도)를 입력해야 합니다. 다시 시도해 주세요.")
                continue
                
            temp = float(parts[0])
            humidity = float(parts[1])
            co = float(parts[2])
            
            # 판정 수행
            state = detector.predict_single(temp, humidity, co)
            
            # 결과 해석
            if state == 0:
                state_str = "정상 (0)"
                desc = "온도가 40°C 미만이며, Isolation Forest 모델에서 정상 범주로 판정했습니다."
            elif state == 1:
                state_str = "경고 (1)"
                desc = "온도가 40°C 이상이지만, Isolation Forest 모델에서 정상 범주로 판정했습니다."
            else:  # state == 2
                state_str = "위험 (2)"
                desc = "Isolation Forest 모델에서 이상치(Outlier)로 감지되었습니다."
                
            print(f"--> 판정 결과: {state_str}")
            print(f"    상세 설명: {desc}")
            
            # Supabase에 실시간 데이터 저장
            try:
                url = os.environ.get("SUPABASE_URL")
                key = os.environ.get("SUPABASE_ANON_KEY")
                if url and key:
                    from supabase import create_client
                    supabase = create_client(url, key)
                    supabase.table("sensor_logs2").insert({
                        "temperature_c": temp,
                        "humidity_percent": humidity,
                        "co_ppm": co,
                        "status_code": state
                    }).execute()
                    print("--> [Supabase] 데이터 저장 완료!")
            except Exception as e:
                print(f"--> [Supabase] [경고] 데이터 저장 실패: {e}")

            
        except ValueError:
            print("[에러] 올바른 숫자 형식으로 입력해 주세요.")
        except KeyboardInterrupt:
            print("\n인터랙티브 테스트를 종료합니다.")
            break

if __name__ == "__main__":
    interactive_test(detector)
