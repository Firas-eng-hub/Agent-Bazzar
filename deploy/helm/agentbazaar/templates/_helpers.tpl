{{/* Labels put on every object, so `kubectl get all -l app.kubernetes.io/part-of=agentbazaar` finds them */}}
{{- define "ab.labels" -}}
app.kubernetes.io/part-of: agentbazaar
app.kubernetes.io/managed-by: {{ .Release.Service }}
{{- end }}

{{/* Tracing block shared by every Dapr Configuration */}}
{{- define "ab.daprTracing" -}}
tracing:
  samplingRate: "0"   # no trace backend in the cluster yet (Jaeger/OTel in M5)
{{- end }}
