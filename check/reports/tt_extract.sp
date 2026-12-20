* NGSPICE file created from tt_um_ac_pre_amp.ext - technology: sky130A

.subckt TOP VDD GND IN OUT
X0 GND a_n6960_534# GND sky130_fd_pr__res_high_po_0p69 l=66.32
X1 a_n6960_534# IN OUT GND sky130_fd_pr__nfet_01v8 ad=4.8 pd=32.6 as=4.8 ps=32.6 w=16 l=1.5
X2 a_n7052_3919# VDD GND sky130_fd_pr__res_high_po_0p69 l=45.36
X3 OUT a_n7052_3919# GND sky130_fd_pr__res_high_po_0p69 l=45.35
X4 GND IN GND sky130_fd_pr__res_high_po_0p69 l=15.49
X5 IN VDD GND sky130_fd_pr__res_high_po_0p69 l=7.34
.ends

.subckt tt_um_ac_pre_amp clk ena rst_n ua[2] ua[3] ua[4] ua[5] ua[6] ua[7] ui_in[0]
+ ui_in[1] ui_in[2] ui_in[3] ui_in[4] ui_in[5] ui_in[6] ui_in[7] uio_in[0] uio_in[1]
+ uio_in[2] uio_in[3] uio_in[4] uio_in[5] uio_in[6] uio_in[7] uio_oe[0] uio_oe[1]
+ uio_oe[2] uio_oe[3] uio_oe[4] uio_oe[5] uio_oe[6] uio_oe[7] uio_out[0] uio_out[1]
+ uio_out[2] uio_out[3] uio_out[4] uio_out[5] uio_out[6] uio_out[7] uo_out[0] uo_out[1]
+ uo_out[2] uo_out[3] uo_out[4] uo_out[5] uo_out[6] uo_out[7] VDPWR VGND IN OUT
XTOP_0 VDPWR VGND IN OUT TOP
.ends

