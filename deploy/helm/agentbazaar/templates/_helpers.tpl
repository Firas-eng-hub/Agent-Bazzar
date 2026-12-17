{{/* Labels put on every object, so `kubectl get all -l app.kubernetes.io/part-of=agentbazaar` finds them */}}
{{- define "ab.labels" -}}
app.kubernetes.io/part-of: agentbazaar
app.kubernetes.io/managed-by: {{ .Release.Service }}
{{- end }}

{{/* Tracing block shared by every Dapr Configuration */}}
{{- define "ab.daprTracing" -}}
tracing:
  samplingRate: {{ .Values.tracing.samplingRate | quote }}
  otel:                          # M5 step 11: OTLP gRPC straight to Jaeger (templates/jaeger.yaml)
    endpointAddress: "jaeger.{{ .Release.Namespace }}.svc.cluster.local:4317"
    isSecure: false              # in-cluster plain gRPC; the sidecar-to-sidecar traffic itself stays mTLS
    protocol: grpc
{{- end }}
