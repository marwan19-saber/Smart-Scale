# Smart Scale

Classifies 6 items from a photo: apple, banana, lemon, onion, potato, tomato.
Classical machine learning only, no deep learning.

## Files
| File | What it is |
|---|---|
| `Smart_Scale_Dataset.ipynb` | Builds, cleans and prepares the data, trains the SVM |
| `Smart_Scale_Notebook_Guide.pdf` | Full guide. Start at page 2 |
| `smart_scale_selected.npz` | The 128 selected features, ready for training |
| `smart_scale_svm_best.joblib` | Trained SVM (scikit-learn 1.6.1) |

## Data
87,381 clean images. They are too large for GitHub: ask the team for the Google Drive link.

## Results
| Model | Features | Balanced accuracy on val |
|---|---|---|
| SVM | all 2,048 | 88.4% |
| SVM | selected 128 | **91.0%** |

## Start
Open the PDF at page 2. Choose models with val, and use test only once at the end.
