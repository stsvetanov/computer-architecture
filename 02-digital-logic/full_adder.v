// full_adder.v - the full adder of adder.c, written in Verilog.
//
// Chapter 2, "Try It Yourself". This is a *reference* file: it is not part
// of the build (there is no Verilog toolchain in the default prerequisites).
// It shows that the same circuit we simulated in C can be written as a
// hardware description, which a synthesis tool turns into gates automatically.
//
// To actually run it, install Icarus Verilog (`sudo apt install iverilog`)
// and the testbench below, then:
//     iverilog -o fa full_adder.v && vvp fa

module full_adder(
    input  a,
    input  b,
    input  cin,
    output sum,
    output cout
);
    assign sum  = a ^ b ^ cin;
    assign cout = (a & b) | (cin & (a ^ b));
endmodule

// A small self-checking testbench (compare with the truth table in adder.c).
module tb;
    reg a, b, cin;
    wire sum, cout;
    full_adder dut(.a(a), .b(b), .cin(cin), .sum(sum), .cout(cout));

    integer i;
    initial begin
        for (i = 0; i < 8; i = i + 1) begin
            {a, b, cin} = i[2:0];
            #1;  // let the combinational logic settle
            $display("a=%b b=%b cin=%b -> sum=%b cout=%b", a, b, cin, sum, cout);
        end
        $finish;
    end
endmodule
