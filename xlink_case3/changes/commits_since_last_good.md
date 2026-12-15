# Commits since the last fully passing nightly (2026-12-01)

## 9c41e7a  PWM-129: refactor dead-time counter  (design team)
```diff
--- a/rtl/pwm_hb.v
+++ b/rtl/pwm_hb.v
@@ always block @@
-      if (edge_)          dt <= deadtime;
+      if (edge_)          dt <= deadtime - 4'd1;   // count includes the edge cycle
```

## 3b7d210  VER-77: add test R11 (duty = 0)  (verification team)
```diff
--- a/tb/tb_pwm_hb.v
+++ b/tb/tb_pwm_hb.v
+    // R11 added by VER-77: with duty = 0 the low side must be ...
+    if (sel("R11")) begin
+      ... if (ls) ... "duty=0: LS is on, expected LS off" ...
```
