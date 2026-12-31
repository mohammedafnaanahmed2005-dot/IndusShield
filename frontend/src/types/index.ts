export interface UserInfo {
  id: string;
  employee_id?: string;
  full_name: string;
  email: string;
  role: "admin" | "employee";
  department: string;
  designation: string;
  status: string;
  biometric_consent: boolean;
  has_face_profile?: boolean;
  has_typing_profile?: boolean;
  baseline_wpm?: number;
  expected_typing_seconds?: number;
  is_demo?: boolean;
  session?: {
    id: string;
    status: string;
    risk_score: number;
    risk_level: string;
    face_verified: boolean;
    typing_verified: boolean;
    otp_verified: boolean;
    monitoring_active: boolean;
    location_label?: string;
  };
}

export interface LiveAlert {
  id: string;
  event_type: string;
  severity: "INFO" | "WARNING" | "HIGH" | "CRITICAL";
  employee?: string;
  risk_score?: number;
  message: string;
  timestamp: string;
}

export interface TypingMetrics {
  wpm: number;
  avg_hold_ms: number;
  avg_inter_key_ms: number;
  rhythm_variance: number;
  avg_pause_ms: number;
  duration_seconds: number;
}

export interface FaceOverlayData {
  bbox?: { x: number; y: number; w: number; h: number };
  eyes?: Array<{ x: number; y: number; w: number; h: number }>;
  iris_points?: Array<{ x: number; y: number; r: number }>;
  frame_size?: { w: number; h: number };
  status?: string;
}
