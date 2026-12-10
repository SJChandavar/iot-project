# Crop Recommendation Dataset Directory

Place a public crop recommendation CSV dataset here named:

`Crop_recommendation.csv`

Expected columns:
- `N` (Nitrogen ratio / mg/kg)
- `P` (Phosphorus ratio / mg/kg)
- `K` (Potassium ratio / mg/kg)
- `temperature` (degrees Celsius)
- `humidity` (relative humidity %)
- `ph` (soil pH)
- `rainfall` (mm)
- `label` (target crop name)

If `Crop_recommendation.csv` is not present when running `python ml/train_model.py`,
the training script generates a clearly labelled **synthetic development fallback**
dataset so the software can be demonstrated offline. A model trained on the
synthetic fallback is for software engineering demonstration only and is **not**
scientifically validated for real agronomic decisions.
