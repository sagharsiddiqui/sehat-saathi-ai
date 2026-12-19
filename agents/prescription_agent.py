from services.groq_service import extract_prescription, SAMPLE_EXTRACTION
import copy
def extract(file_bytes,filename,api_key=None): return extract_prescription(file_bytes,filename,api_key)
def sample(): 
    out=copy.deepcopy(SAMPLE_EXTRACTION); out["note"]="Built-in sample prescription extraction for demo. Verify every field."; return out
