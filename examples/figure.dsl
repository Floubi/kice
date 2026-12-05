@version: "1.1.0"
@frame: x=-0.8, y=-0.8, width=3.4, height=5.2
@axes: xMin=-0.6, xMax=2.5, yMin=-0.6, yMax=4.3, showLabels=false
O: FreePoint(0, 0)
f: Function("x^2", xMin=-0.5, xMax=2.05)
g: Function("2*x", xMin=-0.3, xMax=2.1)
P: Intersect(f, g, index=1)
---annotations---
h_O: Annotation(O, visible=true, pointSize=0)
a_f: Annotation(f, visible=true)
a_g: Annotation(g, visible=true)
a_P: Annotation(P, visible=true, label="$\mathrm{P}$", labelPosition="right", labelDistance=13, pointSize=2)
tO: Text(x=-0.25, y=-0.3, text="$\mathrm{O}$", isLatex=true)
tx: Text(x=2.4, y=-0.3, text="$x$", isLatex=true)
ty: Text(x=-0.3, y=4.2, text="$y$", isLatex=true)
