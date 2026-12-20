import os
import shutil
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CORE = os.path.join(ROOT, "public", "js", "scanner_core.js")

pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")


def run(script):
	out = subprocess.run(["node", "-e", "const C=require(%r);const a=require('assert');%s" % (CORE, script)],
		capture_output=True, text=True, timeout=30)
	assert out.returncode == 0, out.stderr
	return out.stdout


INDEX = '{items:[["A","Apple","Nos",0],["S","Serial","Nos",1],["B","Batch","Kg",2]],barcodes:{"111":0,"222":1}}'


def test_clean_code():
	run('a.equal(C.cleanCode(" 123\\r\\n"),"123");a.equal(C.cleanCode(5),"");a.equal(C.cleanCode("a\\u0000b"),"");a.equal(C.cleanCode("x".repeat(141)),"")')


def test_local_lookup_by_barcode_then_code():
	run('const i=%s;a.equal(C.lookupLocal(i,"111").item_code,"A");a.equal(C.lookupLocal(i,"b").item_code,"B");'
		'a.equal(C.lookupLocal(i,"222").serial,true);a.equal(C.lookupLocal(i,"zzz"),null);a.equal(C.lookupLocal(null,"A"),null);'
		'a.equal(C.lookupLocal(i,"constructor"),null)' % INDEX)


def test_scans_add_up_and_bump_the_revision():
	run('const s=C.newState("Receive");const it={item_code:"A",item_name:"Apple",uom:"Nos"};C.addScan(s,it);C.addScan(s,it);C.addScan(s,{item_code:"B"},3);'
		'a.equal(s.lines.length,2);a.equal(s.lines[0].qty,2);a.equal(s.lines[1].qty,3);a.equal(s.rev,3);a.equal(C.isDirty(s),true)')


def test_serial_and_batch_items_are_refused():
	run('const s=C.newState("Receive");a.throws(()=>C.addScan(s,{item_code:"S",serial:true}),/blocked/);a.throws(()=>C.addScan(s,{item_code:"B",batch:true}),/blocked/);a.equal(s.lines.length,0);a.equal(s.rev,0)')


def test_set_quantity_rules():
	run('const s=C.newState("Issue");C.addScan(s,{item_code:"A"});C.setQty(s,"A",4);a.equal(s.lines[0].qty,4);'
		'a.throws(()=>C.setQty(s,"A",-1),/bad_qty/);a.throws(()=>C.setQty(s,"A","x"),/bad_qty/);C.setQty(s,"A",0);a.equal(s.lines.length,0);'
		'const c=C.newState("Count");C.addScan(c,{item_code:"A"});C.setQty(c,"A",0);a.equal(c.lines.length,1);a.equal(c.lines[0].qty,0)')


def test_snapshot_is_what_the_server_wants():
	run('const s=C.newState("Transfer");C.setWarehouse(s,"source","W1");C.setWarehouse(s,"target","W2");C.addScan(s,{item_code:"A",item_name:"x"},2);'
		'a.deepEqual(C.snapshot(s),{kind:"Transfer",source_warehouse:"W1",target_warehouse:"W2",rev:3,base:0,lines:[{item_code:"A",qty:2}]});'
		'a.throws(()=>C.setWarehouse(s,"nope","W"),/bad_field/)')


def test_reconcile_decisions():
	run('const sv=(rev)=>({kind:"Receive",source:"",target:"W",rev:rev,lines:[{item_code:"A",qty:1}]});'
		'let l=C.newState("Receive");a.equal(C.reconcile(l,null).action,"keep");C.addScan(l,{item_code:"A"});a.equal(C.reconcile(l,null).action,"push");'
		# based on what the server has: push our edits
		'const based=C.newState("Receive");based.base=3;a.equal(C.reconcile(based,sv(3)).action,"keep");C.addScan(based,{item_code:"A"});a.equal(C.reconcile(based,sv(3)).action,"push");'
		# the server moved on: adopt when clean, ask when dirty (even when the server number is LOWER or equal to our edit count)
		'const clean=C.newState("Receive");clean.base=1;const r=C.reconcile(clean,sv(5));a.equal(r.action,"adopt");a.equal(r.state.base,5);a.equal(C.isDirty(r.state),false);'
		'a.equal(C.reconcile(based,sv(5)).action,"conflict");a.equal(C.reconcile(based,sv(1)).action,"conflict");'
		# a device that never saw the session but has work, and the server has one
		'const fresh=C.newState("Receive");C.addScan(fresh,{item_code:"Y"});a.equal(C.reconcile(fresh,sv(1)).action,"conflict")')


def test_session_finished_elsewhere_is_dropped_not_revived():
	run('const s=C.newState("Receive");C.addScan(s,{item_code:"A"});C.markSynced(s,1,4);a.equal(s.base,4);'
		'a.equal(C.reconcile(s,null).action,"gone");C.addScan(s,{item_code:"A"});a.equal(C.reconcile(s,null).action,"gone")')


def test_conflict_choice_keeps_a_copy_the_server_will_accept():
	run('const l=C.newState("Receive");C.addScan(l,{item_code:"A"},2);const server={kind:"Receive",source:"",target:"W",rev:5,lines:[{item_code:"B",qty:9}]};'
		'const mine=C.resolveConflict(l,server,"device");a.equal(mine.base,5);a.equal(C.isDirty(mine),true);a.equal(mine.lines[0].item_code,"A");a.equal(C.snapshot(mine).base,5);'
		'const theirs=C.resolveConflict(l,server,"server");a.equal(theirs.base,5);a.equal(C.isDirty(theirs),false);a.equal(theirs.lines[0].item_code,"B");a.equal(l.base,0)')


def test_marking_synced_never_goes_back_and_records_the_server_revision():
	run('const s=C.newState("Receive");C.addScan(s,{item_code:"A"});C.addScan(s,{item_code:"A"});C.markSynced(s,2,7);C.markSynced(s,1,6);'
		'a.equal(s.synced_rev,2);a.equal(s.base,7);a.equal(C.isDirty(s),false);C.addScan(s,{item_code:"A"});a.equal(C.isDirty(s),true);a.equal(C.snapshot(s).base,7)')


def test_quantity_edits_are_bounded_and_blank_input_is_ignored():
	run('const s=C.newState("Receive");C.addScan(s,{item_code:"A"});const before=s.rev;'
		'C.setQty(s,"A","");a.equal(s.lines[0].qty,1);a.equal(s.rev,before);a.throws(()=>C.setQty(s,"A","abc"),/bad_qty/);a.equal(s.lines[0].qty,1);'
		'C.setQty(s,"A",1e12);a.equal(s.lines[0].qty,C.MAX_QTY);a.throws(()=>C.setQty(s,"A",-3),/bad_qty/);a.equal(s.lines[0].qty,C.MAX_QTY)')


def test_local_lookup_prefers_the_item_code_like_the_server_does():
	run('const i={items:[["A","Apple","Nos",0],["111","Pear","Nos",0]],barcodes:{"111":0}};a.equal(C.lookupLocal(i,"111").item_code,"111")')
