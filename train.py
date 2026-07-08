import pandas as pd
import numpy as np
from sklearn.model_selection import train_test_split
from sklearn.ensemble import IsolationForest
import joblib

# 1. 데이터 로드 및 전처리
file_path = "synthetic_sensor_data3.csv"
data = pd.read_csv(file_path)

# 특성 선택
features = ['Temperature_C', 'Humidity_Percent', 'CO_ppm']
X = data[features]

# 데이터 분할 (학습 데이터 80%, 테스트 데이터 20%)
X_train, X_test = train_test_split(X, test_size=0.2, random_state=42)

print(f"전체 데이터 수: {len(X)}")
print(f"학습용 데이터 수: {len(X_train)}")
print(f"테스트용 데이터 수: {len(X_test)}")

# Isolation Forest 모델 정의 및 학습
# contamination은 데이터 세트 내의 이상치 비율을 정의합니다. 
# synthetic_sensor_data3.csv는 이미 온도가 40 이상인 이상치가 제거된 상태이므로
# auto 또는 아주 작은 비율(예: 0.02)로 설정하여 학습합니다.
iso_forest = IsolationForest(contamination=0.02, random_state=42)
iso_forest.fit(X_train)

# 학습된 모델 저장 (추후 서비스나 추론에 사용 가능)
joblib.dump(iso_forest, "anomaly_detect_model.pkl")
print("Isolation Forest 모델 학습 및 저장 완료 (anomaly_detect_model.pkl)\n")


# 2. 하이브리드 탐지 클래스 정의
class HybridAnomalyDetector:
    def __init__(self, model):
        self.model = model

    def predict_single(self, temp, humidity, co):
        """
        단일 입력 데이터에 대한 3단계 판정 로직
        결과값: 0 (정상), 1 (경고), 2 (위험)
        """
        # Isolation Forest 예측 진행
        # input 형식: [[Temperature_C, Humidity_Percent, CO_ppm]]
        features_input = np.array([[temp, humidity, co]])
        iso_pred = self.model.predict(features_input)[0]  # 1: 정상, -1: 이상치
        
        # 3단계 판정 로직 적용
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
        # Isolation Forest 예측 진행
        iso_preds = self.model.predict(df)  # 1: 정상, -1: 이상치
        
        # 온도 컬럼 획득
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


# 하이브리드 탐지 객체 생성
detector = HybridAnomalyDetector(iso_forest)

# 3. 테스트 데이터 예측 및 결과 집계
test_predictions = detector.predict_batch(X_test)

# 각 상태별 개수 집계
unique, counts = np.unique(test_predictions, return_counts=True)
count_dict = dict(zip(unique, counts))

print("=== 테스트 데이터 예측 결과 집계 ===")
print(f"정상 (0): {count_dict.get(0, 0)}개")
print(f"경고 (1): {count_dict.get(1, 0)}개")
print(f"위험 (2): {count_dict.get(2, 0)}개")
print("===================================\n")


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
            
        except ValueError:
            print("[에러] 올바른 숫자 형식으로 입력해 주세요.")
        except KeyboardInterrupt:
            print("\n인터랙티브 테스트를 종료합니다.")
            break

# 인터랙티브 루프 실행
if __name__ == "__main__":
    interactive_test(detector)
