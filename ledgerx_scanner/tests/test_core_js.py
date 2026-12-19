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
		'a.deepEqual(C.snapshot(s),{kind:"Transfer",source_warehouse:"W1",target_warehouse:"W2",rev:3,lines:[{item_code:"A",qty:2}]});'
		'a.throws(()=>C.setWarehouse(s,"nope","W"),/bad_field/)')


def test_reconcile_decisions():
	run('const sv=(rev)=>({kind:"Receive",source:"",target:"W",rev:rev,lines:[{item_code:"A",qty:1}]});'
		'let l=C.newState("Receive");a.equal(C.reconcile(l,null).action,"keep");C.addScan(l,{item_code:"A"});a.equal(C.reconcile(l,null).action,"push");'
		'a.equal(C.reconcile(l,sv(1)).action,"keep");a.equal(C.reconcile(l,sv(0)).action,"push");'
		'const clean=C.newState("Receive");const r=C.reconcile(clean,sv(5));a.equal(r.action,"adopt");a.equal(r.state.rev,5);a.equal(C.isDirty(r.state),false);'
		'a.equal(C.reconcile(l,sv(5)).action,"conflict")')


def test_conflict_choice_keeps_a_copy_the_server_will_accept():
	run('const l=C.newState("Receive");C.addScan(l,{item_code:"A"},2);const server={kind:"Receive",source:"",target:"W",rev:5,lines:[{item_code:"B",qty:9}]};'
		'const mine=C.resolveConflict(l,server,"device");a.equal(mine.rev,6);a.equal(C.isDirty(mine),true);a.equal(mine.lines[0].item_code,"A");'
		'const theirs=C.resolveConflict(l,server,"server");a.equal(theirs.rev,5);a.equal(C.isDirty(theirs),false);a.equal(theirs.lines[0].item_code,"B");a.equal(l.rev,1)')


def test_marking_synced_never_goes_back():
	run('const s=C.newState("Receive");C.addScan(s,{item_code:"A"});C.addScan(s,{item_code:"A"});C.markSynced(s,2);C.markSynced(s,1);a.equal(s.synced_rev,2);a.equal(C.isDirty(s),false);C.addScan(s,{item_code:"A"});a.equal(C.isDirty(s),true)')
