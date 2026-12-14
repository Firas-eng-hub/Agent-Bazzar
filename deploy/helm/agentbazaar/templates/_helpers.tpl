{{/* Labels put on every object, so `kubectl get all -l app.kubernetes.io/part-of=agentbazaar` finds them */}}
{{- define "ab.labels" -}}
app.kubernetes.io/part-of: agentbazaar
app.kubernetes.io/managed-by: {{ .Release.Service }}
{{- end }}
