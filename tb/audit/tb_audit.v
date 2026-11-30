// tb_audit.v -- directed-test harness for the audit-brv32p-bugs branch.
// Loads +hex=<file> into the instruction ROM, optionally forces the timer
// interrupt at +irq_at=<cycle>, runs +cycles=<n> and dumps state.
`timescale 1ns / 1ps
module tb_audit;
  reg clk = 0, rst_n = 0;
  always #5 clk = ~clk;
  wire [31:0] gpio_out; wire uart_tx;
  brv32_mcu #(.IMEM_DEPTH(256), .DMEM_DEPTH(256), .INIT_FILE("")) dut (
    .clk(clk), .rst_n(rst_n), .gpio_in(32'b0), .gpio_out(gpio_out),
    .uart_rx(1'b1), .uart_tx(uart_tx));
  reg [1023:0] hexf; integer cycles, irq_at, i;
  initial begin
    if (!$value$plusargs("hex=%s", hexf)) begin $display("no +hex"); $finish; end
    if (!$value$plusargs("cycles=%d", cycles)) cycles = 600;
    if (!$value$plusargs("irq_at=%d", irq_at)) irq_at = -1;
    #1 $readmemh(hexf, dut.u_imem.mem);
    #20 rst_n = 1;
    if (irq_at >= 0) begin
      repeat (irq_at) @(posedge clk);
      force dut.timer_irq = 1'b1;
    end
    repeat (cycles) @(posedge clk);
    for (i = 1; i < 32; i = i + 1) $display("R%0d=%08x", i, dut.u_core.u_regfile.regs[i]);
    $display("PC=%08x", dut.u_core.pc);
    $display("MSTATUS=%08x MEPC=%08x MCAUSE=%08x MTVAL=%08x", dut.u_core.u_csr.mstatus,
             dut.u_core.u_csr.mepc, dut.u_core.u_csr.mcause, dut.u_core.u_csr.mtval);
    for (i = 0; i < 16; i = i + 1) $display("D%0d=%08x", i,
        {dut.u_dmem.mem[4*i+3], dut.u_dmem.mem[4*i+2], dut.u_dmem.mem[4*i+1], dut.u_dmem.mem[4*i]});
    $finish;
  end
endmodule
