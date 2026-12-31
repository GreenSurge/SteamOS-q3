"""limit_ufs.py UFS_QCOM_C: puts the write guard into Meta's drivers/scsi/ufs/ufs-qcom.c.

The driver then refuses every command that writes to the headset's storage, except
  * inside the pieces of SteamOS's own file (/data/steamos/disk.img),
  * inside boot_a, only while the parameter q3_boot is 1. Once it is 0 it stays 0.
Where those places are is different in every headset. They stand in a table in the finished ufs_qcom.ko, which the installer fills in
(installer/storage.py). As built the table is empty: then nothing at all can be written.
"""
import sys

GUARD = r'''
/* Quest 3 SteamOS: this driver only writes inside the places of q3_table. */
#include <scsi/scsi_cmnd.h>
#include <scsi/scsi_host.h>
#include <scsi/scsi_device.h>
#include <scsi/scsi_eh.h>
#include <scsi/scsi_proto.h>
#include <asm/unaligned.h>
#define Q3_PIECES 4096
#define Q3_BOOT_LUN 4
/* Filled in by the installer after the build, so the compiler must not assume it is empty. Blocks of 4096 bytes. */
static const volatile struct {
	char mark[16];
	u32 version, count;
	u64 boot_first, boot_last;
	struct { u64 at; u32 n, zero; } piece[Q3_PIECES];
} q3_table = { .mark = "Q3STEAMOS-TABLE", .version = 1 };

static int (*q3_queuecommand)(struct Scsi_Host *, struct scsi_cmnd *);
static atomic_t q3_refused = ATOMIC_INIT(0);
module_param_named(q3_refused, q3_refused.counter, int, 0444);
static atomic_t q3_written = ATOMIC_INIT(0);
module_param_named(q3_written, q3_written.counter, int, 0444);
static bool q3_boot;
static bool q3_boot_live;
static int q3_boot_set(const char *val, const struct kernel_param *kp)
{
	bool want;
	int err = kstrtobool(val, &want);

	if (err)
		return err;
	if (want && q3_boot_live)
		return -EPERM;	/* only when the driver is loaded */
	WRITE_ONCE(q3_boot, want);
	return 0;
}
static const struct kernel_param_ops q3_boot_ops = { .set = q3_boot_set, .get = param_get_bool };
module_param_cb(q3_boot, &q3_boot_ops, &q3_boot, 0644);

/* q3_allowed: begin */
static bool q3_allowed(u64 lun, u64 at, u64 n, bool boot)
{
	int low = 0, high = (int)q3_table.count - 1;

	if (q3_table.version != 1 || q3_table.count > Q3_PIECES || !n || at + n < at)
		return false;
	if (lun == Q3_BOOT_LUN)
		return boot && q3_table.boot_first && at >= q3_table.boot_first && at + n - 1 <= q3_table.boot_last;
	if (lun != 0)
		return false;
	while (low <= high) {
		int mid = (low + high) / 2;
		u64 first = q3_table.piece[mid].at, last = first + q3_table.piece[mid].n;

		if (at < first)
			high = mid - 1;
		else if (at >= last)
			low = mid + 1;
		else	/* the first block of every piece is its marker, only Quest OS writes it */
			return at > first && at + n <= last;
	}
	return false;
}
/* q3_allowed: end */

static bool q3_inside(struct scsi_cmnd *cmd)
{
	u64 at;
	u32 n;

	if (cmd->device->sector_size != 4096)
		return false;
	if (cmd->cmnd[0] == WRITE_10) {
		at = get_unaligned_be32(cmd->cmnd + 2);
		n = get_unaligned_be16(cmd->cmnd + 7);
	} else if (cmd->cmnd[0] == WRITE_16) {
		at = get_unaligned_be64(cmd->cmnd + 2);
		n = get_unaligned_be32(cmd->cmnd + 10);
	} else {
		return false;
	}
	return scsi_bufflen(cmd) == (u64)n * 4096 && q3_allowed(cmd->device->lun, at, n, READ_ONCE(q3_boot));
}

static int q3_limited_queuecommand(struct Scsi_Host *host, struct scsi_cmnd *cmd)
{
	switch (cmd->cmnd[0]) {
	case TEST_UNIT_READY: case REQUEST_SENSE: case INQUIRY: case REPORT_LUNS:
	case MODE_SENSE: case MODE_SENSE_10: case READ_CAPACITY: case SERVICE_ACTION_IN_16:
	case READ_6: case READ_10: case READ_16: case START_STOP: case SYNCHRONIZE_CACHE:
		if (cmd->sc_data_direction != DMA_TO_DEVICE)
			return q3_queuecommand(host, cmd);
	}
	if (q3_inside(cmd)) {
		atomic_inc(&q3_written);
		return q3_queuecommand(host, cmd);
	}
	if (atomic_inc_return(&q3_refused) <= 20)
		pr_warn("q3-limited: refused command 0x%02x\n", cmd->cmnd[0]);
	scsi_build_sense_buffer(0, cmd->sense_buffer, DATA_PROTECT, 0x27, 0);
	cmd->result = (DRIVER_SENSE << 24) | (DID_OK << 16) | SAM_STAT_CHECK_CONDITION;
	cmd->scsi_done(cmd);
	return 0;
}

'''
HOOK = '''	/* before the first disk is looked for */
	q3_boot_live = true;
	if (hba->host->hostt->queuecommand != q3_limited_queuecommand) {
		q3_queuecommand = hba->host->hostt->queuecommand;
		hba->host->hostt->queuecommand = q3_limited_queuecommand;
	}
	pr_info("q3-limited: writing only inside SteamOS's own %u pieces\\n", q3_table.count);
'''


def limited(source):
    if "q3_table" in source:
        return source
    if "q3_" in source:
        raise ValueError("another guard is in this file already, start from Meta's own")
    start = "static int ufs_qcom_init(struct ufs_hba *hba)\n{"
    bind = "\t/* Make a two way bind between the qcom host and the hba */\n\thost->hba = hba;\n\tufshcd_set_variant(hba, host);\n"
    for part in (start, bind):
        if source.count(part) != 1:
            raise ValueError("ufs-qcom.c is from another kernel")
    return source.replace(start, GUARD.lstrip("\n") + start).replace(bind, bind + HOOK)


if __name__ == "__main__":
    path = sys.argv[1]
    text = open(path, encoding="utf-8").read()
    open(path, "w", encoding="utf-8", newline="\n").write(limited(text))
    print("the write guard is in")
