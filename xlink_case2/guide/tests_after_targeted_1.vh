    // ===== First tests, written from the spec =====
    idle;                                                       done("A1_reset_state");
    cyc(1,0,8'h11); cyc(1,0,8'h22); cyc(1,0,8'h33);
    cyc(0,1,0); cyc(0,1,0); cyc(0,1,0);                         done("A2_write_three_read_back_in_order");
    for (i = 0; i < 4; i = i + 1) cyc(1,0,8'h44 + i);
    for (i = 0; i < 4; i = i + 1) cyc(0,1,0);                   done("A3_fill_then_drain");
    // ===== Targeted tests 1: the two boundary cases =====
    do_reset; cyc(0,1,0);                                       done("B1_read_when_empty_is_ignored");
    do_reset; for (i = 0; i < 4; i = i + 1) cyc(1,0,8'h50 + i);
    cyc(1,0,8'h99); for (i = 0; i < 4; i = i + 1) cyc(0,1,0);   done("B2_write_when_full_is_ignored");
