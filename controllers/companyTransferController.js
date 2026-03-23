const CompanyTransfer = require('../models/CompanyTransfer');
const BranchManager = require('../models/BranchManager');
const FieldVisitor = require('../models/FieldVisitor');
const WalletTransaction = require('../models/WalletTransaction');
const WalletRequest = require('../models/WalletRequest');
const multer = require('multer');
const path = require('path');
const fs = require('fs');

// Configure Multer
const storage = multer.diskStorage({
    destination: (req, file, cb) => cb(null, 'public/uploads/receipts/'),
    filename: (req, file, cb) => cb(null, `${Date.now()}-${file.originalname}`)
});
exports.upload = multer({ storage });

const log = (msg) => {
    console.log(`[CTRL] ${msg}`);
};

// ─── Submit a New Transfer ─────────────────────────────────────
exports.submitTransfer = async (req, res) => {
    try {
        const { amount, depositorName, depositorNic, note } = req.body;
        const receiptUrl = req.file ? `/uploads/receipts/${req.file.filename}` : req.body.receiptUrl;

        const transfer = await CompanyTransfer.create({
            userId: req.user._id,
            userModel: req.user.userRole === 'manager' ? 'BranchManager' : 'FieldVisitor',
            userRole: req.user.role,
            amount,
            depositorName,
            depositorNic,
            receiptUrl,
            note,
            status: 'pending'
        });

        // Parallel entry in walletrequests to keep collections synced if needed
        await WalletRequest.create({
            fvId: req.user._id,
            amount,
            fvNote: note,
            status: 'pending',
            isProcessed: false
        });

        res.status(201).json(transfer);
    } catch (err) {
        res.status(400).json({ message: err.message });
    }
};

exports.getPendingTransfers = async (req, res) => {
    try {
        const pendingTransfers = await CompanyTransfer.find({ status: 'pending' })
            .select('-receiptUrl')
            .sort({ createdAt: -1 })
            .lean();

        res.json(pendingTransfers);
    } catch (err) {
        log(`CRITICAL ERROR in getPendingTransfers: ${err.message}`);
        console.error('getPendingTransfers Error:', err);
        res.status(500).json({ message: 'Server error' });
    }
};

// ─── Get All Transfers ─────────────────────────────────────────
exports.getAllTransfers = async (req, res) => {
    try {
        const transfers = await CompanyTransfer.find()
            .select('-receiptUrl')
            .sort({ createdAt: -1 })
            .lean();
        if (transfers && transfers.length > 0) {
            log(`getAllTransfers: Returning ${transfers.length} items. First ID: ${transfers[0]._id}`);
        }
        res.json(transfers);
    } catch (err) {
        res.status(500).json({ message: 'Server error' });
    }
};

// ─── Get Single Transfer (Detail with Image) ───────────────────
exports.getTransferById = async (req, res) => {
    const { id } = req.params;
    try {
        log(`getTransferById lookup for ID: ${id}`);
        // Try standard findById first (leaned to avoid huge overhead)
        let transfer = await CompanyTransfer.findById(id).lean();

        if (!transfer) {
            // Raw collection search handles String vs ObjectId mismatch
            transfer = await CompanyTransfer.collection.findOne({ _id: id });

            if (!transfer) {
                const { ObjectId } = require('mongoose').Types;
                if (ObjectId.isValid(id)) {
                    transfer = await CompanyTransfer.collection.findOne({ _id: new ObjectId(id) });
                }
            }
        }

        if (transfer) {
            const keys = Object.keys(transfer);
            const rUrl = transfer.receiptUrl || transfer.receiptURL || '';
            log(`Serving transfer detail for ID: ${id}. Keys: ${JSON.stringify(keys)}. hasReceipt: ${!!rUrl}, len: ${rUrl.length}, start: ${rUrl.substring(0, 20)}`);
        }

        if (!transfer) {
            return res.status(404).json({ message: 'Transfer not found' });
        }

        res.json({
            success: true,
            data: transfer
        });
    } catch (err) {
        res.status(500).json({ message: 'Server error' });
    }
};

// ─── Get Receipt Image Directly ────────────────────────────────
exports.getTransferReceipt = async (req, res) => {
    const { id } = req.params;
    log(`getTransferReceipt hit for ID: ${id}`);
    try {
        let transfer = await CompanyTransfer.findById(id).select('receiptUrl').lean();
        if (!transfer) {
            log(`NotFound by findById: ${id}. Trying raw collection...`);
            transfer = await CompanyTransfer.collection.findOne({ _id: id }, { projection: { receiptUrl: 1 } });
            if (!transfer) {
                const { ObjectId } = require('mongoose').Types;
                if (ObjectId.isValid(id)) {
                    transfer = await CompanyTransfer.collection.findOne({ _id: new ObjectId(id) }, { projection: { receiptUrl: 1 } });
                }
            }
        }

        if (!transfer || !transfer.receiptUrl) {
            log(`Transfer or Receipt NOT FOUND in DB for ID: ${id}`);
            return res.status(404).send('Receipt not found');
        }

        log(`Found transfer for receipt. URL length: ${transfer.receiptUrl.length}. Starts with: ${transfer.receiptUrl.substring(0, 20)}`);


        const rUrl = transfer.receiptUrl;
        if (rUrl.startsWith('/9j/') || rUrl.startsWith('iVBORw') || rUrl.length > 100) {
            // It's likely base64
            const base64Data = rUrl.includes(',') ? rUrl.split(',')[1] : rUrl;
            const img = Buffer.from(base64Data, 'base64');
            res.writeHead(200, {
                'Content-Type': 'image/jpeg',
                'Content-Length': img.length
            });
            res.end(img);
            log(`Streaming of receipt image FINISHED for ID: ${id}`);
        } else {
            // It's a URL
            res.redirect(rUrl);
        }
    } catch (err) {
        res.status(500).send('Server error');
    }
};

// ─── Approve Transfer ──────────────────────────────────────────
exports.approveTransfer = async (req, res) => {
    const { id } = req.params;
    log(`approveTransfer hit for ID: ${id}`);
    try {
        const { approvedAmount, note } = req.body;

        // Robust lookup for the transfer document (exclude massive receiptUrl)
        let transfer = await CompanyTransfer.findById(id).select('-receiptUrl');
        if (!transfer) {
            transfer = await CompanyTransfer.collection.findOne({ _id: id }, { projection: { receiptUrl: 0 } });
            if (!transfer) {
                const { ObjectId } = require('mongoose').Types;
                if (ObjectId.isValid(id)) {
                    transfer = await CompanyTransfer.collection.findOne({ _id: new ObjectId(id) }, { projection: { receiptUrl: 0 } });
                }
            }
        }

        if (!transfer) return res.status(404).json({ message: 'Transfer not found' });
        if (transfer.status !== 'pending') return res.status(400).json({ message: 'Already processed' });

        const amountToCredit = parseFloat(approvedAmount || transfer.amount);

        // 1. Update User Balance - Robust lookup for User
        const UserMod = transfer.userModel === 'BranchManager' ? BranchManager : FieldVisitor;
        const userId = transfer.userId;
        let user = await UserMod.findById(userId);
        if (!user) {
            user = await UserMod.collection.findOne({ _id: userId });
            if (!user) {
                const { ObjectId } = require('mongoose').Types;
                if (ObjectId.isValid(userId)) {
                    user = await UserMod.collection.findOne({ _id: new ObjectId(userId) });
                }
            }
        }

        if (!user) {
            log(`User NOT FOUND for ID: ${userId} in model ${transfer.userModel}`);
            throw new Error('User not found');
        }

        // Directly update balance using raw collection operation
        await UserMod.collection.updateOne(
            { _id: user._id },
            { $inc: { walletBalance: -amountToCredit } }
        );
        const updatedBalance = (user.walletBalance || 0) - amountToCredit;

        // 2. Log Wallet Transaction
        await WalletTransaction.create({
            userId: user._id,
            userModel: transfer.userModel,
            type: 'transfer',
            amount: amountToCredit,
            balanceAfter: updatedBalance,
            reference: `Company Transfer Approved: ${transfer._id}`
        });

        // 3. Mark Company Transfer Approved using raw update
        await CompanyTransfer.collection.updateOne(
            { _id: transfer._id },
            {
                $set: {
                    status: 'approved',
                    approvedAmount: amountToCredit,
                    approvedBy: req.user.email,
                    approvedAt: new Date(),
                    note: note
                }
            }
        );

        res.json({ success: true, message: 'Transfer approved successfully' });
    } catch (err) {
        log(`Error in approveTransfer: ${err.message}`);
        res.status(500).json({ message: err.message });
    }
};

// ─── Decline Transfer ──────────────────────────────────────────
exports.declineTransfer = async (req, res) => {
    const { id } = req.params;
    log(`declineTransfer hit for ID: ${id}`);
    try {
        let transfer = await CompanyTransfer.findById(id).select('-receiptUrl');
        if (!transfer) {
            transfer = await CompanyTransfer.collection.findOne({ _id: id }, { projection: { receiptUrl: 0 } });
            if (!transfer) {
                const { ObjectId } = require('mongoose').Types;
                if (ObjectId.isValid(id)) {
                    transfer = await CompanyTransfer.collection.findOne({ _id: new ObjectId(id) }, { projection: { receiptUrl: 0 } });
                }
            }
        }

        if (!transfer) return res.status(404).json({ message: 'Transfer not found' });

        const { note } = req.body;

        await CompanyTransfer.collection.updateOne(
            { _id: transfer._id },
            {
                $set: {
                    status: 'declined',
                    approvedBy: req.user.email,
                    approvedAt: new Date(),
                    note: note
                }
            }
        );

        res.json({ success: true, message: 'Transfer declined successfully' });
    } catch (err) {
        log(`Error in declineTransfer: ${err.message}`);
        res.status(500).json({ message: 'Server error' });
    }
};
