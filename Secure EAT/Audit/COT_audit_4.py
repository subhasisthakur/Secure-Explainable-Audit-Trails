import torch
import numpy as np
from transformers import AutoModelForSequenceClassification, AutoTokenizer
import json

class MultiStepPolynomialVerifier:
    def __init__(self, model_name: str = "cross-encoder/nli-deberta-v3-large"):
        """Initializes tokenizer, model, and extracts frozen classification weights."""
        print(f"Loading weights from {model_name}...")
        self.tokenizer = AutoTokenizer.from_pretrained(model_name)
        self.model = AutoModelForSequenceClassification.from_pretrained(
            model_name, 
            output_hidden_states=True
        )
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self.model.to(self.device)
        self.model.eval()

        # Extract static classification head projection weights
        classifier_layer = self.model.classifier
        with torch.no_grad():
            self.W = classifier_layer.weight.cpu().numpy()  # Shape: (3, 1024)
            self.b = classifier_layer.bias.cpu().numpy()    # Shape: (3,)
            
        # Class mapping matrix signature
        self.labels = ["contradiction", "entailment", "neutral"]

    def extract_cls_embedding(self, premise: str, hypothesis: str) -> np.ndarray:
        """Processes text pair to capture the raw 1024-dimensional joint [CLS] vector."""
        inputs = self.tokenizer(premise, hypothesis, return_tensors="pt", truncation=True)
        inputs = {k: v.to(self.device) for k, v in inputs.items()}
        
        with torch.no_grad():
            outputs = self.model(**inputs)
            final_layer = outputs.hidden_states[-1]
            cls_vector = final_layer[0, 0, :].cpu().numpy()
        return cls_vector

    def evaluate_polynomial_probabilities(self, h_cls: np.ndarray, degree: int = 4) -> dict:
        """
        Executes pure polynomial mapping pipeline:
        1. Linear projection: z = h * W^T + b
        2. Taylor Expansion Softmax approximation
        """
        # Step 1: Compute 3D Logit array
        logits = np.dot(self.W, h_cls) + self.b
        
        # Step 2: Evaluate Taylor polynomial terms (Default 4th-degree)
        poly_terms = []
        for z in logits:
            term = 1.0
            factorial = 1.0
            for d in range(1, degree + 1):
                factorial *= d
                term += (z ** d) / factorial
            poly_terms.append(term)
        
        # Step 3: Compute rational multinomial fraction probabilities
        poly_terms = np.array(poly_terms)
        probabilities = poly_terms / np.sum(poly_terms)
        
        # Map values to corresponding labels
        scores = {self.labels[i]: float(probabilities[i]) for i in range(3)}
        scores["prediction"] = self.labels[np.argmax(logits)]
        return scores

    def verify_multi_step_cot(self, initial_context: str, cot_steps: list, neutral_threshold: float = 0.5) -> dict:
        """Iterates through consecutive CoT steps using a rolling polynomial premise engine."""
        accumulated_premise = initial_context
        history = []
        
        print(f"\n======================================================================")
        print(f"STARTING MULTI-STEP POLYNOMIAL COT VERIFICATION")
        print(f"======================================================================")
        print(f"Initial Ground Truth Context:\n -> \"{initial_context}\"\n")

        for idx, step in enumerate(cot_steps):
            step_num = idx + 1
            print(f"Evaluating Step {step_num}: \"{step}\"")
            
            # 1. Capture interactive geometry data
            h_cls = self.extract_cls_embedding(accumulated_premise, step)
            
            # 2. Evaluate using pure polynomial functions
            scores = self.evaluate_polynomial_probabilities(h_cls, degree=4)
            prediction = scores["prediction"]
            
            print(f"  ├─ Polynomial Verdict: {prediction.upper()}")
            print(f"  └─ Probs -> Entailment: {scores['entailment']:.4f} | Neutral: {scores['neutral']:.4f} | Contradiction: {scores['contradiction']:.4f}")
            
            step_report = {"step": step_num, "text": step, "scores": scores, "status": "CLEARED"}
            
            # 3. Dynamic logic gate evaluation
            if prediction == "contradiction":
                step_report["status"] = "FAILED (Contradiction)"
                history.append(step_report)
                print(f"\n LOGICAL FAILURE: Step {step_num} directly contradicts verified premises. Halting pipeline.")
                return {"success": False, "failed_at_step": step_num, "history": history}
                
            elif prediction == "neutral" or scores["neutral"] > neutral_threshold:
                step_report["status"] = "FAILED (Unsupported Leap / Hallucination)"
                history.append(step_report)
                print(f"\n LOGICAL FAILURE: Step {step_num} introduces a neutral, unprovable claim. Halting pipeline.")
                return {"success": False, "failed_at_step": step_num, "history": history}

            # 4. Success State: Append cleared trace to the running premise base
            accumulated_premise += f" {step}"
            history.append(step_report)
            print(f"  └─ Status: STEP CLEARED AND ACCUMULATED\n")
            
        print("🎉 SUCCESS: Entire multi-step Chain of Thought verified via polynomial expansion.")
        return {"success": True, "failed_at_step": None, "history": history}

            

           

