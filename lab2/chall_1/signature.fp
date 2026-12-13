classes = win,unix,other

[tcp:request]

label = s:unix:FreeBSD:Custom_Signature
sig   = 4:64:0:1400:65535,9:mss,nop,ws,sok,ts:df,id+:0
